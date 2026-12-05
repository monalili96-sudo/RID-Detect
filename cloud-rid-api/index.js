'use strict';

/**
 * RID 态势平台 · 后端云函数（事件函数 + HTTP 访问服务）
 * 业务逻辑全部下沉到 PostgreSQL PL/pgSQL（db.rpc），本文件只做 HTTP 边界 + 鉴权 + 编排。
 * 事件函数经 HTTP 访问服务暴露：event = { httpMethod, path, headers, queryString, body }
 * 返回 { statusCode, headers, body }
 */

const cloudbase = require('@cloudbase/node-sdk');
const crypto = require('crypto');

const app = cloudbase.init({ env: cloudbase.SYMBOL_CURRENT_ENV });
const db = app.rdb({ database: 'public' });

const VERSION = '0.1.0';
const API_PREFIX = '/api';

// ---------------- 工具 ----------------
function json(body, statusCode = 200, extraHeaders = {}) {
  return {
    statusCode,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...extraHeaders },
    body: JSON.stringify(body)
  };
}
function ok(body) { return json(body, 200); }
function fail(code, message, status = 200, detail = {}) {
  // 业务错误统一返回与 code 后三位对齐的 HTTP 状态；
  // 若调用方显式传入非 200 状态（如锁定 423 / 试用到期 403 / 未知接口 404）则优先采用。
  const httpStatus = status !== 200 ? status
    : Math.floor(code / 100) === 10 ? 401
    : Math.floor(code / 100) === 40 ? 429
    : Math.floor(code / 100) === 50 ? 500 : 400;
  return json({ code, message, detail }, httpStatus);
}
// 数据库/RPC 错误：透出错误摘要到 detail（截断），便于排查
function dbFail(error, message = '服务器内部错误') {
  const msg = (error && (error.message || error.reason)) || (typeof error === 'string' ? error : '') || '';
  return fail(50500, message, 500, msg ? { error: String(msg).slice(0, 300) } : {});
}

// ---------------- 密码哈希 (pbkdf2_sha256$iter$salt_b64$hash_b64) ----------------
function hashPassword(password, iter = 200000, salt = crypto.randomBytes(16)) {
  const hash = crypto.pbkdf2Sync(password, salt, iter, 32, 'sha256');
  return `pbkdf2_sha256$${iter}$${salt.toString('base64')}$${hash.toString('base64')}`;
}
function verifyPassword(password, stored) {
  try {
    const [algo, iterStr, saltB64, hashB64] = stored.split('$');
    if (algo !== 'pbkdf2_sha256') return false;
    const salt = Buffer.from(saltB64, 'base64');
    const iter = parseInt(iterStr, 10);
    const hash = crypto.pbkdf2Sync(password, salt, iter, 32, 'sha256');
    return crypto.timingSafeEqual(hash, Buffer.from(hashB64, 'base64'));
  } catch { return false; }
}

function genToken() { return crypto.randomBytes(32).toString('hex'); }

// ---------------- 角色层级 & 能力位（与 db/migrations/014 的 v_role_caps、web/js/rbac.js 严格对齐）----------------
// 层级：数值越小权限越高（superadmin=0 最强 … user=4 最弱）
const ROLE_LEVEL = { superadmin: 0, admin: 1, org_admin: 2, group_admin: 3, user: 4 };
const ROLE_DEFAULT_CAPS = {
  superadmin:  { upload: true,  device_edit: true,  alarm_config: true,  export: true,  org_manage: true,  audit_view: true },
  admin:       { upload: true,  device_edit: true,  alarm_config: true,  export: true,  org_manage: true,  audit_view: true },
  org_admin:   { upload: true,  device_edit: true,  alarm_config: true,  export: true,  org_manage: true,  audit_view: true },
  group_admin: { upload: true,  device_edit: true,  alarm_config: true,  export: true,  org_manage: true,  audit_view: false },
  user:        { upload: true,  device_edit: false, alarm_config: false, export: false, org_manage: false, audit_view: false }
};
// 计算账号「有效能力位」= 角色默认 ⊕ 显式覆盖（覆盖值中非 true 的键回落到默认）。
function effectiveCaps(role, override) {
  const base = ROLE_DEFAULT_CAPS[role] || ROLE_DEFAULT_CAPS.user;
  const out = {};
  for (const k of Object.keys(base)) out[k] = (override && override[k] === true) ? true : base[k];
  return out;
}

// ---------------- RPC（经 postgREST /rpc 端点；@cloudbase/node-sdk 未暴露 db.rpc）----------------
// db.url 为 /v1/rdb/rest 基址；db.fetch 已注入 Accept-Profile:public 与云端鉴权 token。
// 业务函数均为 SECURITY DEFINER，函数内部信任 Node 层已认证的 p_account_id / p_role。
async function rpc(funcName, args) {
  const url = new URL(db.url + '/rpc/' + funcName);
  const res = await db.fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(args || {})
  });
  let body = null;
  try { body = await res.json(); } catch { body = null; }
  if (!res.ok) return { data: null, error: body || { message: 'rpc failed', code: String(res.status) } };
  return { data: body, error: null };
}

// 判定 RPC 错误是否「目标函数尚未部署」（postgREST 在 /rpc/<func> 不存在时返回
// P0001/404 并带 "Could not find the function" / "does not exist" 文案）。
// 用于 A.5 的优雅降级：017 增强函数未上线时回退到 015 既有函数。
function fnMissing(error) {
  const m = (error && (error.message || error.reason || error.hint || '')) || (typeof error === 'string' ? error : '') || '';
  return /Could not find the function|does not exist|undefined function|function .* does not exist/i.test(m);
}

// ---------------- 鉴权 ----------------
async function getActor(token) {
  if (!token) return null;
  const { data, error } = await db
    .from('tokens')
    .select('account_id, expires_at, revoked')
    .eq('token', token)
    .single();
  if (error || !data || data.revoked) return null;
  if (new Date(data.expires_at).getTime() < Date.now()) return null;
  const acc = await db.from('accounts')
    .select('id, role, display_name, username, must_change_pwd, status, org_id, parent_account_id, caps')
    .eq('id', data.account_id).single();
  if (acc.error || !acc.data || acc.data.status !== 'active') return null;
  // 有效能力位：供 org_manage 等权限判定使用（与 PG 侧 rid_role_default_caps 口径一致）
  const caps = effectiveCaps(acc.data.role, acc.data.caps);
  return {
    account_id: data.account_id, role: acc.data.role, display_name: acc.data.display_name,
    username: acc.data.username, must_change_pwd: acc.data.must_change_pwd,
    org_id: acc.data.org_id, parent_account_id: acc.data.parent_account_id, caps
  };
}

// 登录用账号查询：优先取含 5 级层级新列(org_id/account_type/caps/parent_account_id)，
// 若 011 迁移（orgs + accounts 扩展列）尚未上线导致列不存在，则回退到旧列集合，避免整支登录崩溃。
async function fetchLoginAccount(username) {
  // ⚠️ password_hash 必须在这里查出来 —— login 的 verifyPassword 依赖它。
  //    漏掉会导致任何密码都校验失败（表现为 10400 用户名或密码错误）。
  const fullCols = 'id,role,display_name,username,must_change_pwd,status,org_id,account_type,caps,parent_account_id,failed_count,locked_until,password_hash';
  const legacyCols = 'id,role,display_name,username,must_change_pwd,status,failed_count,locked_until,password_hash';
  let acc = await db.from('accounts').select(fullCols).eq('username', username).single();
  if (acc.error) {
    const msg = (acc.error && (acc.error.message || '')) || '';
    if (/column|does not exist|relation/.test(msg)) {
      acc = await db.from('accounts').select(legacyCols).eq('username', username).single();
    }
  }
  return acc;
}

// 取客户端 IP（网关透传）
function clientIp(headers) { return (headers && (headers['x-real-ip'] || headers['x-forwarded-for'] || '')) || ''; }

// ---------------- 品牌（个性化）辅助 ----------------
// 取当前生效品牌：accountId 为 null 时返回平台级（登录页未登录场景）。
// 失败或函数未上线时回退默认平台品牌，保证 /auth/me、/auth/login、/api/branding 都能带出 branding 字段。
async function fetchBranding(accountId) {
  const { data, error } = await rpc('rid_brand_get', { p_account_id: accountId || null });
  if (error || !data) {
    return { scope: 'platform', platform_name: null, logo_data: null, login_bg_data: null, primary_color: '#1E88E5', welcome_text: null };
  }
  return data;
}

// ---------------- 路由 ----------------
async function handle(method, path, query, headers, body) {
  // 公开端点
  if (path === `${API_PREFIX}/health`) {
    return ok({ status: 'ok', time: new Date().toISOString(), version: VERSION });
  }

  // 登录
  if (path === `${API_PREFIX}/auth/login` && method === 'POST') {
    const { username, password, client_type } = body || {};
    if (!username || !password) return fail(10400, '用户名或密码错误');
    const acc = await fetchLoginAccount(username);
    if (acc.error || !acc.data) return fail(10400, '用户名或密码错误');
    const a = acc.data;
    const ip = clientIp(headers);

    // 账号锁定检查（failed_count/locked_until 列已有；旧逻辑未启用，此处接入）
    if (a.locked_until && new Date(a.locked_until).getTime() > Date.now()) {
      const retryAfter = Math.max(0, Math.ceil((new Date(a.locked_until).getTime() - Date.now()) / 1000));
      return fail(10423, '账号已锁定，请稍后再试', 423, { retry_after: retryAfter });
    }
    if (a.status && a.status !== 'active') return fail(10403, '账号已被禁用');

    // 密码校验：留在 Node 侧（verifyPassword + timingSafeEqual，constant-time 比较更可靠）。
    // 明文密码的哈希比对绝不下沉 PG；强度策略由 rid_password_ok 单独负责（仅用于建号/改密）。
    const pwdOk = verifyPassword(password, a.password_hash);
    if (!pwdOk) {
      // 失败累计；达阈值则锁定（由 SECURITY DEFINER 函数写，Node 仅 SELECT 权限）
      const lf = await rpc('rid_account_login_failed', { p_account_id: a.id, p_ip: ip, p_max_fails: 5, p_lock_minutes: 15 });
      if (!lf.error && lf.data && lf.data.locked) {
        return fail(10423, '账号已锁定，请稍后再试', 423, { retry_after: lf.data.retry_after || 900 });
      }
      return fail(10400, '用户名或密码错误');
    }

    // 登录成功：重置失败计数 + 更新 last_login（函数未上线则回退旧 rid_account_touch_login）
    const lo = await rpc('rid_account_login_ok', { p_account_id: a.id, p_ip: ip });
    if (lo.error) await rpc('rid_account_touch_login', { p_account_id: a.id });

    // 单位级试用状态（按账号维度判定能否登录）；函数未上线则跳过
    let trial = null;
    const ts = await rpc('rid_account_trial_state', { p_account_id: a.id });
    if (!ts.error && ts.data) {
      trial = {
        account_type: ts.data.account_type,
        trial_end: ts.data.trial_end,
        days_left: ts.data.days_left,
        expired: !!ts.data.expired
      };
      if (trial.expired) {
        // 试用到期：拒绝登录，明确错误码并带试用来历
        return fail(10405, '试用已到期，请联系管理员', 403, { account_type: trial.account_type, trial_end: trial.trial_end, days_left: trial.days_left });
      }
    }

    // token 签发（rid_token_issue 内部踢掉旧会话）；未上线则回退 rid_token_create
    const token = genToken();
    const days = client_type === 'mp' ? 30 : 7;
    const expires = new Date(Date.now() + days * 86400000).toISOString();
    let kicked = 0;
    const iss = await rpc('rid_token_issue', { p_token: token, p_account_id: a.id, p_client_type: client_type || 'web', p_expires_at: expires, p_ip: ip });
    if (iss.error) {
      await rpc('rid_token_create', { p_token: token, p_account_id: a.id, p_client_type: client_type || 'web', p_expires_at: expires, p_ip: ip });
    } else {
      kicked = (iss.data && typeof iss.data.kicked === 'number') ? iss.data.kicked : 0;
    }

    // 响应：保留老字段，新增 5 级角色/caps/org_id/trial/顶号提示
    // ⚠️ caps 必须做「角色默认 ⊕ 显式覆盖」合并：accounts.caps 只存覆盖值（可能为 {}），
    //    直接透传会让前端拿到空 caps 而判成零权限、界面全线瘫痪。
    //    合并口径与 db/migrations/014 的 v_role_caps、web/js/rbac.js 的 defaultCaps 三处一致。
    const effectiveCaps = Object.assign({}, ROLE_DEFAULT_CAPS[a.role] || ROLE_DEFAULT_CAPS.user, a.caps || {});
    return ok({
      token,
      role: a.role,
      display_name: a.display_name,
      must_change_pwd: a.must_change_pwd,
      expires_at: expires,
      caps: effectiveCaps,
      org_id: a.org_id || null,
      trial,
      kicked_old_session: kicked > 0,
      branding: await fetchBranding(a.id)
    });
  }

  // ================= 自助注册（公开，鉴权前放行）=================
  // 平台是公网可访问的，登录页需要「注册新账号」入口。
  // 安全底线：角色固定 user，不接受请求里的 role 字段。
  if (path === `${API_PREFIX}/auth/register` && method === 'POST') {
    const { username, password, display_name, org_short_code, phone } = body || {};
    if (!username || !password) return fail(30453, '请填写用户名和密码');

    // (1) 平台是否开放自助注册（sys_settings.allow_self_register，缺省视为开启）
    const reg = await db.from('sys_settings').select('value').eq('key', 'allow_self_register').single();
    const allowReg = reg.error ? true : (String(reg.data && reg.data.value).toLowerCase() !== 'false');
    if (!allowReg) return fail(30454, '当前平台未开放注册，请联系管理员');

    // (2) 用户名格式
    const uname = String(username).trim();
    if (!/^[A-Za-z0-9_]{3,32}$/.test(uname)) {
      return fail(30453, '用户名需 3-32 位字母、数字或下划线');
    }

    // (3) 用户名唯一
    const dup = await db.from('accounts').select('id').eq('username', uname).single();
    if (!dup.error && dup.data) return fail(30450, '该用户名已被注册');

    // (4) 密码强度（PG 侧 rid_password_ok）
    const pw = await rpc('rid_password_ok', { p_password: String(password) });
    if (pw.error || !pw.data || pw.data.ok !== true) {
      const reason = (pw.data && pw.data.reason) || '';
      let msg = '密码不符合安全要求';
      if (/8|length/.test(reason)) msg = '密码长度至少 8 位';
      else if (/数字/.test(reason)) msg = '密码必须包含数字';
      else if (/字母/.test(reason)) msg = '密码必须包含字母';
      return fail(30451, msg, 400, { reason });
    }

    // (5) 手机号格式（若填了）
    let phoneVal = null;
    if (phone != null && String(phone).trim() !== '') {
      phoneVal = String(phone).trim();
      if (!/^1[3-9]\d{9}$/.test(phoneVal)) {
        return fail(30456, '手机号格式不正确', 400, { reason: 'phone' });
      }
    }

    // (6) 单位代码（可选）：填了则按 4 位缩写查单位，查不到即报错
    let orgId = null, orgName = null, shortCode = null;
    if (org_short_code != null && String(org_short_code).trim() !== '') {
      shortCode = String(org_short_code).trim().toUpperCase();
      const oc = await rpc('rid_org_by_short_code', { p_short_code: shortCode });
      if (oc.error || !oc.data) return fail(30452, '单位代码不正确，请向管理员确认');
      orgId = oc.data.id; orgName = oc.data.name;
    }

    // 建号：角色固定 user，actor_role 传 'system' 表示系统代建（绕过层级校验）
    const hash = hashPassword(String(password));
    const created = await rpc('rid_account_create', {
      p_username: uname,
      p_hash: hash,
      p_display_name: (display_name != null && String(display_name).trim()) ? String(display_name).trim() : uname,
      p_role: 'user',
      p_org_id: orgId,
      p_caps: {},
      p_account_type: 'permanent',
      p_actor_role: 'system',
      p_org_short_code: shortCode
    });
    if (created.error) {
      const e = (created.error && created.error.message) || '';
      if (/username_exists/.test(e)) return fail(30450, '该用户名已被注册');
      if (/org_code_not_found/.test(e)) return fail(30452, '单位代码不正确，请向管理员确认');
      return dbFail(created.error, '注册失败，请稍后重试');
    }
    if (created.data && created.data.error) {
      if (created.data.error === 'username_exists') return fail(30450, '该用户名已被注册');
      if (created.data.error === 'org_code_not_found') return fail(30452, '单位代码不正确，请向管理员确认');
      return fail(30451, '注册失败，请检查填写内容');
    }

    // 补写 phone（rid_account_create 不接受该列，写操作必须走 PG 函数，故此处用 update）
    if (phoneVal && created.data && created.data.id) {
      await rpc('rid_account_set_phone', { p_account_id: created.data.id, p_phone: phoneVal });
    }

    // 审计
    await rpc('rid_audit_log', {
      p_account_id: (created.data && created.data.id) || null,
      p_action: 'self_register',
      p_target_type: 'account',
      p_target_id: uname,
      p_detail: { username: uname, org_id: orgId, org_name: orgName, phone: phoneVal }
    });

    return ok({ ok: true, username: uname, org_name: orgName, need_approval: false });
  }

  // ================= 忘记密码：申请重置（公开）=================
  // ⚠️ 安全取舍：正式产品应「无论账号是否存在都返回相同响应」以避免泄露账号存在性。
  //    当前是内部演示阶段，明确提示对用户更有用，故按明确错误实现。
  //    将来接短信通道时，建议改为：未知账号也返回 {ok:true} 但不发短信。
  if (path === `${API_PREFIX}/auth/forgot-password` && method === 'POST') {
    const { username, phone } = body || {};
    if (!username || !phone) return fail(30456, '请填写用户名和手机号');

    const acc = await db.from('accounts').select('id,status,phone').eq('username', String(username).trim()).single();
    if (acc.error || !acc.data) return fail(30456, '用户名或手机号不正确');
    if (acc.data.status && acc.data.status !== 'active') return fail(30456, '用户名或手机号不正确');
    if (!acc.data.phone || String(acc.data.phone).trim() !== String(phone).trim()) {
      return fail(30456, '用户名或手机号不正确');
    }

    const gen = await rpc('rid_reset_code_create', { p_account_id: acc.data.id });
    if (gen.error || !gen.data || gen.data.ok !== true) {
      return dbFail(gen.error || { message: 'reset code gen failed' }, '重置码生成失败，请稍后重试');
    }
    // ⚠️ 当前无短信通道，重置码直接返回给前端展示（演示模式）。
    //    接入短信服务后应改为「只发短信、此处不再返回 reset_code」。
    return ok({ ok: true, hint: '重置码已生成', reset_code: gen.data.code, expires_at: gen.data.expires_at });
  }

  // ================= 忘记密码：核销重置码改密码（公开）=================
  if (path === `${API_PREFIX}/auth/reset-password` && method === 'POST') {
    const { username, reset_code, new_password } = body || {};
    if (!username || !reset_code || !new_password) return fail(30455, '请填写完整信息');

    const pw = await rpc('rid_password_ok', { p_password: String(new_password) });
    if (pw.error || !pw.data || pw.data.ok !== true) {
      const reason = (pw.data && pw.data.reason) || '';
      let msg = '新密码不符合安全要求';
      if (/8|length/.test(reason)) msg = '新密码长度至少 8 位';
      else if (/数字/.test(reason)) msg = '新密码必须包含数字';
      else if (/字母/.test(reason)) msg = '新密码必须包含字母';
      return fail(30451, msg, 400, { reason });
    }

    const vf = await rpc('rid_reset_code_verify', { p_username: String(username).trim(), p_code: String(reset_code) });
    if (vf.error || !vf.data || vf.data.ok !== true) {
      return fail(30455, '重置码错误或已过期');
    }

    const hash = hashPassword(String(new_password));
    // consume 内会一并清零 failed_count / locked_until 并同步 pwd_salt
    const cs = await rpc('rid_reset_code_consume', { p_account_id: vf.data.account_id, p_hash: hash });
    if (cs.error || !cs.data || cs.data.ok !== true) {
      return fail(30455, '重置码错误或已过期');
    }

    await rpc('rid_audit_log', {
      p_account_id: vf.data.account_id,
      p_action: 'password_reset',
      p_target_type: 'account',
      p_target_id: String(username).trim(),
      p_detail: { username: String(username).trim() }
    });

    return ok({ ok: true });
  }

  // 品牌：登录页也能取（未登录取平台级）—— 鉴权前放行
  if (path === `${API_PREFIX}/branding` && method === 'GET') {
    const t = (headers['x-token'] || headers['authorization'] || '').replace(/^Bearer\s+/i, '');
    const actor0 = t ? await getActor(t) : null;
    // 已登录取「平台级为底、本单位覆盖」的生效品牌；未登录（或 token 失效）取纯平台级
    const branding = await fetchBranding(actor0 ? actor0.account_id : null);
    return ok(branding);
  }

  // 需要 token 的端点
  const actor = await getActor((headers['x-token'] || headers['authorization'] || '').replace(/^Bearer\s+/i, ''));
  if (!actor) return fail(10401, '登录已过期，请重新登录', 401);

  if (path === `${API_PREFIX}/auth/logout` && method === 'POST') {
    await rpc('rid_token_revoke', { p_token: (headers['x-token'] || '') });
    return ok({ ok: true });
  }
  if (path === `${API_PREFIX}/auth/me` && method === 'GET') {
    // 增强：含 org_id/org_name/caps/trial/parent_account_id（由 rid_account_profile 提供）
    const prof = await rpc('rid_account_profile', { p_account_id: actor.account_id });
    if (prof.error || !prof.data) {
      // 降级：函数未上线时返回基础信息（不含 org_name/caps/trial）
      return ok({
        id: actor.account_id, username: actor.username, role: actor.role,
        display_name: actor.display_name, must_change_pwd: actor.must_change_pwd,
        caps: Object.assign({}, ROLE_DEFAULT_CAPS[actor.role] || ROLE_DEFAULT_CAPS.user),
        branding: await fetchBranding(actor.account_id)
      });
    }
    const p = prof.data;
    // 同样做一次合并兜底：即使 PG 函数返回的 caps 意外为空，也不要让前端拿到空权限
    const meCaps = Object.assign({}, ROLE_DEFAULT_CAPS[p.role || actor.role] || ROLE_DEFAULT_CAPS.user, p.caps || {});
    return ok({
      id: actor.account_id,
      username: actor.username,
      role: p.role || actor.role,
      display_name: p.display_name || actor.display_name,
      must_change_pwd: actor.must_change_pwd,
      org_id: p.org_id || null,
      org_name: p.org_name || null,
      caps: meCaps,
      trial: p.trial || null,
      parent_account_id: p.parent_account_id || null,
      branding: await fetchBranding(actor.account_id)
    });
  }
  if (path === `${API_PREFIX}/auth/change-password` && method === 'POST') {
    const { old_password, new_password } = body || {};
    const acc = await db.from('accounts').select('password_hash').eq('id', actor.account_id).single();
    if (acc.error || !acc.data || !verifyPassword(old_password, acc.data.password_hash)) return fail(10400, '原密码错误');
    if (!new_password) return fail(30411, '新密码不能为空', 400, { reason: '新密码不能为空' });
    // 新密码强度校验（服务端强制，走 rid_password_ok 纯强度模式 p_account_id 缺省）
    const sp = await rpc('rid_password_ok', { p_password: new_password });
    if (!sp.error && sp.data && sp.data.ok === false) {
      return fail(30411, '新密码强度不足', 400, { reason: sp.data.reason || '密码至少 8 位且需同时包含数字和英文' });
    }
    if (sp.error) {
      // 降级：函数未上线时，Node 侧兜底强度校验（≥8 位且含数字+英文）
      if (!/^(?=.*[0-9])(?=.*[A-Za-z]).{8,}$/.test(new_password)) {
        return fail(30411, '新密码强度不足', 400, { reason: '密码至少 8 位且需同时包含数字和英文' });
      }
    }
    await rpc('rid_account_set_password', { p_account_id: actor.account_id, p_hash: hashPassword(new_password), p_must_change: false });
    return ok({ ok: true });
  }

  // ---------------- 个性化定制：品牌 + 用户偏好 ----------------

  // 保存品牌（需相应范围权限；权限/大小校验在 PG 函数内完成）
  if (path === `${API_PREFIX}/branding` && method === 'PUT') {
    const { scope_type, scope_id, patch } = body || {};
    if (!scope_type || !patch || typeof patch !== 'object') return fail(20400, '参数缺失');
    if (scope_type !== 'platform' && scope_type !== 'org') return fail(20400, 'scope_type 非法');
    const sid = scope_type === 'platform' ? 0 : (scope_id != null ? parseInt(scope_id, 10) : 0);
    const { data, error } = await rpc('rid_brand_put', {
      p_scope_type: scope_type,
      p_scope_id: Number.isFinite(sid) ? sid : 0,
      p_patch: patch,
      p_actor_id: actor.account_id,
      p_actor_role: actor.role,
      p_actor_org_id: actor.org_id || null
    });
    if (error) return dbFail(error, '保存失败');
    if (data && data.error) {
      if (data.error === 'no_permission')    return fail(30440, '无权修改该范围的配置');
      if (data.error === 'image_too_large')  return fail(30441, '图片过大，请压缩后再上传', 400, { which: data.which || null });
      if (data.error === 'invalid_value')    return fail(30442, '参数不合法', 400, data.which ? { which: data.which } : {});
      return fail(30442, data.error);
    }
    return ok({ ok: true });
  }

  // 取当前用户偏好（无行则返回默认，不写库）
  if (path === `${API_PREFIX}/prefs` && method === 'GET') {
    const { data, error } = await rpc('rid_prefs_get', { p_account_id: actor.account_id });
    if (error) return dbFail(error, '查询失败');
    return ok(data || { theme: 'dark', font_scale: 'normal' });
  }

  // 保存当前用户偏好
  if (path === `${API_PREFIX}/prefs` && method === 'PUT') {
    const { theme, font_scale } = body || {};
    if (!theme || !font_scale) return fail(20400, '参数缺失');
    const { data, error } = await rpc('rid_prefs_put', { p_account_id: actor.account_id, p_theme: theme, p_font_scale: font_scale });
    if (error) return dbFail(error, '保存失败');
    if (data && data.error === 'invalid_value') return fail(30442, '参数不合法');
    return ok({ ok: true });
  }

  // 上报（O/A）
  if (path === `${API_PREFIX}/rid/upload` && method === 'POST') {
    if (!(actor.role === 'operator' || actor.role === 'admin')) return fail(10403, '无权限');
    const { detector_sn, model, fw_version, batch_id, records } = body || {};
    if (!batch_id || !Array.isArray(records) || !records.length) return fail(20400, '参数缺失');
    const dedup = await db.from('sys_settings').select('value').eq('key', 'dedup_window_seconds').single();
    const win = dedup.data ? parseInt(dedup.data.value, 10) : 5;
    const { data, error } = await rpc('rid_upsert_batch', {
      p_batch_id: batch_id, p_detector_sn: detector_sn, p_account_id: actor.account_id,
      p_model: model || fw_version || null, p_dedup_window: win, p_records: records
    });
    if (error) return fail(50500, '上报失败', 500, { detail: error.message });
    return ok(data);
  }

  // 态势快照
  if (path === `${API_PREFIX}/map/snapshot` && method === 'GET') {
    const since = query.since ? new Date(query.since) : null;
    const aging = query.aging_minutes ? parseInt(query.aging_minutes, 10) : 30;
    const { data, error } = await rpc('rid_map_snapshot', { p_account_id: actor.account_id, p_role: actor.role, p_since: since, p_aging_minutes: aging });
    if (error) return dbFail(error, '查询失败');
    return ok(data);
  }

  // 记录分页
  if (path === `${API_PREFIX}/records` && method === 'GET') {
    const filters = { from: query.from, to: query.to, sn: query.sn, ua_id: query.ua_id, rssi_min: query.rssi_min, rssi_max: query.rssi_max, model: query.model, sort: query.sort, order: query.order };
    const pager = { page: query.page ? parseInt(query.page, 10) : 1, page_size: query.page_size ? parseInt(query.page_size, 10) : 20 };
    const { data, error } = await rpc('rid_records_search', { p_account_id: actor.account_id, p_role: actor.role, p_filters: filters, p_page: pager });
    if (error) return dbFail(error, '查询失败');
    return ok(data);
  }

  // 单目标轨迹
  if (path === `${API_PREFIX}/track` && method === 'GET') {
    if (!query.sn || !query.ua_id) return fail(20400, '缺少 sn 或 ua_id 参数');
    const { data, error } = await rpc('rid_track_points', { p_account_id: actor.account_id, p_role: actor.role, p_sn: query.sn, p_ua_id: query.ua_id, p_limit: query.limit ? parseInt(query.limit, 10) : 300 });
    if (error) return dbFail(error, '查询失败');
    return ok(data);
  }

  // 仪表盘
  if (path === `${API_PREFIX}/dashboard/stats` && method === 'GET') {
    const { data, error } = await rpc('rid_dashboard_stats', { p_account_id: actor.account_id, p_role: actor.role, p_from: query.from ? new Date(query.from) : null, p_to: query.to ? new Date(query.to) : null });
    if (error) return dbFail(error, '查询失败');
    return ok(data);
  }

  // 设备列表（v2：keyword/status 过滤 + 角色/单位数据范围；返回结构 {devices:[...]} 与旧版一致）
  if (path === `${API_PREFIX}/devices` && method === 'GET') {
    const { data, error } = await rpc('rid_devices_list_v2', {
      p_keyword: query.keyword || null, p_status: query.status || null,
      p_actor_role: actor.role, p_actor_org_id: actor.org_id || null
    });
    if (error) return dbFail(error, '查询失败');
    return ok(data);
  }
  // 单个添加设备（需 device_edit 能力位）
  if (path === `${API_PREFIX}/devices` && method === 'POST') {
    if (!actor.caps || actor.caps.device_edit !== true) return fail(10403, '无权限');
    const { sn, model, alias, account_id, name } = body || {};
    if (!sn) return fail(20400, '缺少 sn');
    const devName = (alias != null && alias !== '') ? alias : (name || null);
    const { data, error } = await rpc('rid_device_create', {
      p_sn: sn, p_model: model || null, p_alias: alias || null,
      p_account_id: account_id != null ? account_id : null,
      p_name: devName, p_actor_id: actor.account_id
    });
    if (error) return dbFail(error, '添加失败');
    if (data && data.error) {
      if (data.error === 'sn_invalid')    return fail(30430, '序列号格式不正确', 400, { reason: data.reason || 'invalid' });
      if (data.error === 'sn_exists')     return fail(30431, '该序列号已存在');
      if (data.error === 'model_invalid') return fail(30434, '设备型号不合法');
      if (data.error === 'account_invalid') return fail(30433, '归属账号不存在或已禁用');
      return fail(30430, data.error);
    }
    return ok({ ok: true, sn });
  }
  // 批量添加设备（需 device_edit 能力位；逐条独立、部分成功）
  if (path === `${API_PREFIX}/devices/batch` && method === 'POST') {
    if (!actor.caps || actor.caps.device_edit !== true) return fail(10403, '无权限');
    const items = (body && Array.isArray(body.items)) ? body.items : null;
    if (!items || items.length < 1 || items.length > 200) return fail(30432, '批量数量需在 1~200 之间');
    const { data, error } = await rpc('rid_device_batch_create', { p_items: items, p_actor_id: actor.account_id });
    if (error) return dbFail(error, '批量添加失败');
    return ok({
      ok: true,
      created: (data && data.created) || 0,
      failed: (data && data.failed) || 0,
      errors: (data && data.errors) || []
    });
  }

  // 心跳（O/A）: 附带 name=设备别名(备注名) → detectors.name(Web 列表别名大字+SN 小字)
  if (path.startsWith(`${API_PREFIX}/devices/`) && path.endsWith('/heartbeat') && method === 'POST') {
    const sn = path.split('/')[3];
    const { lat, lon, lat_wgs84, lon_wgs84, battery, name } = body || {};
    const { data, error } = await rpc('rid_device_upsert', { p_sn: sn, p_model: null, p_fw: null, p_account_id: actor.account_id, p_lat: lat ?? null, p_lon: lon ?? null, p_battery: battery ?? null, p_name: (name === undefined || name === null) ? null : String(name) });
    if (error) return dbFail(error, '心跳失败');
    return ok({ ok: true, server_ts: new Date().toISOString() });
  }

  // 关于页（A）
  if (path === `${API_PREFIX}/meta/about` && method === 'GET') {
    if (!(actor.role === 'admin' || actor.role === 'superadmin')) return fail(10403, '无权限');
    const ret = await db.from('sys_settings').select('key,value');
    const settings = {};
    (ret.data || []).forEach(r => settings[r.key] = r.value);
    return ok({ version: VERSION, deploy_mode: 'cloudbase', db_driver: 'cloudbase-pg-rpc', retention_days: settings.record_retention_days || 180 });
  }

  // 系统配置（A）
  if (path === `${API_PREFIX}/settings` && method === 'GET') {
    if (!(actor.role === 'admin' || actor.role === 'superadmin')) return fail(10403, '无权限');
    const ret = await db.from('sys_settings').select('key,value,description');
    const settings = {};
    (ret.data || []).forEach(r => settings[r.key] = r.value);
    return ok({ settings });
  }

  // ---------------- 阶段 3 补齐：导出 / 设备管理 / 账号管理 / 审计 / 设置 ----------------

  // 导出 CSV（*）
  if (path === `${API_PREFIX}/records/export` && method === 'GET') {
    const filters = { from: query.from, to: query.to, sn: query.sn, ua_id: query.ua_id, rssi_min: query.rssi_min, rssi_max: query.rssi_max, model: query.model, sort: query.sort, order: query.order };
    const { data, error } = await rpc('rid_records_export', { p_account_id: actor.account_id, p_role: actor.role, p_filters: filters });
    if (error) return dbFail(error, '导出失败');
    const rows = (data && data.rows) || [];
    const cols = ['id', 'detector_sn', 'ua_id', 'ua_type', 'model', 'lat', 'lon', 'lat_wgs84', 'lon_wgs84', 'alt', 'speed', 'rssi', 'device_ts', 'server_ts'];
    const esc = v => { if (v === null || v === undefined) return ''; const s = String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const csv = '\uFEFF' + cols.join(',') + '\n' + rows.map(r => cols.map(c => esc(r[c])).join(',')).join('\n');
    return json(csv, 200, { 'content-type': 'text/csv; charset=utf-8', 'content-disposition': 'attachment; filename="rid_records.csv"' });
  }

  // 修改设备（A）
  if (path.startsWith(`${API_PREFIX}/devices/`) && method === 'PUT') {
    const sn = path.split('/')[3];
    const { data, error } = await rpc('rid_device_update', { p_sn: sn, p_patch: body || {}, p_actor_id: actor.account_id });
    if (error) return dbFail(error, '修改失败');
    if (data && data.error) return fail(30404, data.error === 'device_not_found' ? '设备不存在' : data.error);
    return ok({ ok: true, sn });
  }

  // 解绑设备（A）
  if (path.startsWith(`${API_PREFIX}/devices/`) && method === 'DELETE') {
    const sn = path.split('/')[3];
    const { data, error } = await rpc('rid_device_unbind', { p_sn: sn, p_actor_id: actor.account_id });
    if (error) return dbFail(error, '解绑失败');
    if (data && data.error) return fail(30404, data.error === 'device_not_found' ? '设备不存在' : data.error);
    return ok({ ok: true });
  }

  // ---------------- 单位（orgs）管理 ----------------
  // GET：任何登录用户可读；按数据范围过滤（org_admin/group_admin/user 仅本单位）
  if (path === `${API_PREFIX}/orgs` && method === 'GET') {
    const { data, error } = await rpc('rid_orgs_list', { p_actor_role: actor.role, p_actor_org_id: actor.org_id || null });
    if (error) return dbFail(error, '查询失败');
    return ok({ orgs: data || [] });
  }
  // GET /orgs/admin-candidates：候选管理员账号下拉（017 增强；未上线降级到现有账号列表）
  if (path === `${API_PREFIX}/orgs/admin-candidates` && method === 'GET') {
    const cand = await rpc('rid_org_admin_candidates', { p_actor_role: actor.role, p_actor_org_id: actor.org_id || null });
    if (!cand.error && cand.data) {
      return ok({ candidates: cand.data.candidates || cand.data || [] });
    }
    // 降级：017 函数未上线（Could not find the function）→ 回退现有账号列表，过滤出管理级角色
    if (!(cand.error && fnMissing(cand.error))) return dbFail(cand.error, '查询失败');
    const fb = await rpc('rid_accounts_list', { p_actor_role: actor.role, p_actor_org_id: actor.org_id || null });
    if (fb.error || !fb.data) return dbFail(fb.error, '查询失败');
    const allowed = new Set(['superadmin', 'admin', 'org_admin', 'group_admin']);
    const candidates = (fb.data || []).filter((a) => allowed.has(a.role)).map((a) => ({
      id: a.id, username: a.username, display_name: a.display_name, role: a.role,
      taken: false, taken_by_org_id: null, taken_by_org_name: null
    }));
    return ok({ candidates });
  }
  // POST/PUT/DELETE：仅 superadmin / admin
  // A.5：建单位支持 short_code + 操作人审计(p_actor_id)，并按 017 增强错误码映射；
  // 若 017 函数尚未上线则降级到 015 既有签名（无 short_code / p_actor_id）。
  if (path === `${API_PREFIX}/orgs` && method === 'POST') {
    if (!(actor.role === 'superadmin' || actor.role === 'admin')) return fail(10403, '无权限');
    const { name, code, short_code, admin_account_id, lat, lon, address, contact, phone, note, account_type, trial_start, trial_end } = body || {};
    if (!name || !code) return fail(20400, '缺少 name 或 code');

    // 优先调用 017 增强版（带 p_short_code + p_actor_id 审计字段）。
    const args017 = {
      p_name: name, p_code: code, p_short_code: short_code || null,
      p_admin_account_id: admin_account_id != null ? admin_account_id : null,
      p_lat: lat ?? null, p_lon: lon ?? null,
      p_address: address || null, p_contact: contact || null, p_phone: phone || null, p_note: note || null,
      p_account_type: account_type || 'permanent',
      p_trial_start: trial_start || null, p_trial_end: trial_end || null,
      p_actor_id: actor.account_id
    };
    let r = await rpc('rid_org_create', args017);
    // 降级：017 尚未部署 → 回退到 015 既有 10 参签名（去掉 short_code / p_actor_id 两键）。
    if (r.error && fnMissing(r.error)) {
      const args015 = {
        p_name: args017.p_name, p_code: args017.p_code,
        p_admin_account_id: args017.p_admin_account_id,
        p_lat: args017.p_lat, p_lon: args017.p_lon,
        p_address: args017.p_address, p_contact: args017.p_contact, p_phone: args017.p_phone, p_note: args017.p_note,
        p_account_type: args017.p_account_type,
        p_trial_start: args017.p_trial_start, p_trial_end: args017.p_trial_end
      };
      r = await rpc('rid_org_create', args015);
    }
    if (r.error) return dbFail(r.error, '创建失败');
    if (r.data && r.data.error) {
      switch (r.data.error) {
        case 'code_exists':        return fail(30412, '单位编码已存在');
        case 'short_code_invalid': return fail(30420, '单位缩写格式不正确', 400, { reason: r.data.reason || null });
        case 'short_code_taken':   return fail(30421, '单位缩写已被占用');
        case 'admin_taken':        return fail(30422, '该账号已是其他单位管理员', 400, { taken_by: r.data.taken_by || null });
        case 'admin_not_found':    return fail(30423, '管理员账号不存在');
        case 'admin_role_invalid': return fail(30426, '所选账号角色不适用于担任单位管理员');
        default:                   return fail(30412, r.data.error);
      }
    }
    return ok({ ok: true, id: r.data && r.data.id });
  }
  if (path.startsWith(`${API_PREFIX}/orgs/`) && method === 'PUT') {
    if (!(actor.role === 'superadmin' || actor.role === 'admin')) return fail(10403, '无权限');
    const id = parseInt(path.split('/')[3], 10);
    if (!Number.isFinite(id)) return fail(20400, '缺少单位 ID');
    const b = body || {};
    const patch = {};
    // code 不可改（契约规定），仅取允许的列
    // short_code 在白名单内：前端「编辑时留空 = 不传该键」，故用 `k in b` 判断而非值判断，
    // 缺键时 PG 侧 CASE WHEN p_patch ? 'short_code' 保持原值不变（不会误清空）。
    ['name', 'short_code', 'admin_account_id', 'lat', 'lon', 'address', 'contact', 'phone', 'note', 'account_type', 'trial_start', 'trial_end']
      .forEach((k) => { if (k in b) patch[k] = (b[k] === undefined || b[k] === '') ? null : b[k]; });
    const { data, error } = await rpc('rid_org_update', { p_id: id, p_patch: patch, p_actor_role: actor.role, p_actor_org_id: actor.org_id || null });
    if (error) return dbFail(error, '修改失败');
    if (data && data.error) return fail(30412, data.error === 'not_found' ? '单位不存在' : data.error);
    return ok({ ok: true });
  }
  if (path.startsWith(`${API_PREFIX}/orgs/`) && method === 'DELETE') {
    if (!(actor.role === 'superadmin' || actor.role === 'admin')) return fail(10403, '无权限');
    const id = parseInt(path.split('/')[3], 10);
    if (!Number.isFinite(id)) return fail(20400, '缺少单位 ID');
    const { data, error } = await rpc('rid_org_delete', { p_id: id });
    if (error) return dbFail(error, '删除失败');
    if (data && data.error) {
      if (data.error === 'org_has_accounts') return fail(30412, '该单位下还有账号，无法删除');
      return fail(30412, data.error);
    }
    return ok({ ok: true });
  }

  // ---------------- 账号（accounts）管理 ----------------
  // GET：任何登录用户可读；按数据范围过滤；返回有效能力位(caps)、org_name、trial
  if (path === `${API_PREFIX}/accounts` && method === 'GET') {
    const { data, error } = await rpc('rid_accounts_list', { p_actor_role: actor.role, p_actor_org_id: actor.org_id || null });
    if (error) return dbFail(error, '查询失败');
    return ok({ accounts: data || [] });
  }
  // POST：需 org_manage 能力位；密码强度校验；账号名唯一
  // 阶段 A.5 第二步：权限收紧（超管放开；admin 除 superadmin 外；org_admin 仅 group_admin/user 且强制本单位；
  //   group_admin 仅 user 且强制本单位；user 禁止建号）+ 注册关联单位缩写 org_short_code。
  if (path === `${API_PREFIX}/accounts` && method === 'POST') {
    if (!actor.caps || actor.caps.org_manage !== true) return fail(10403, '无权限');
    const { username, password, display_name, role, org_id, caps, account_type, org_short_code } = body || {};
    if (!username || !password) return fail(20400, '缺少 username 或 password');

    // 权限收紧：允许创建的账号角色集合（数值越小层级越高）
    const ROLE_ALLOW = {
      superadmin:  ['superadmin', 'admin', 'org_admin', 'group_admin', 'user'],
      admin:       ['admin', 'org_admin', 'group_admin', 'user'],
      org_admin:   ['group_admin', 'user'],
      group_admin: ['user'],
      user:        []
    };
    const createRole = role || 'user';
    const allowList = ROLE_ALLOW[actor.role];
    if (!allowList) return fail(10403, '您的账号无权创建其他账号');
    if (!allowList.includes(createRole)) return fail(10403, '您的账号无权创建该角色');
    // org_id 约束：superadmin/admin 任意单位；org_admin/group_admin 强制本单位（显式跨单位直接拒绝，不静默改写）
    let finalOrgId = null;
    if (actor.role === 'superadmin' || actor.role === 'admin') {
      finalOrgId = org_id != null ? org_id : null;
    } else {
      if (org_id != null && org_id !== actor.org_id) return fail(10403, '无权在其他单位下创建账号');
      finalOrgId = actor.org_id || null;
    }

    // 密码强度（服务端强制，单参 rid_password_ok）
    const sp = await rpc('rid_password_ok', { p_password: password });
    if (!sp.error && sp.data && sp.data.ok === false) {
      return fail(30411, '密码强度不足', 400, { reason: sp.data.reason || '密码至少 8 位且需同时包含数字和英文' });
    }
    if (sp.error) {
      if (!/^(?=.*[0-9])(?=.*[A-Za-z]).{8,}$/.test(password)) {
        return fail(30411, '密码强度不足', 400, { reason: '密码至少 8 位且需同时包含数字和英文' });
      }
    }
    const { data, error } = await rpc('rid_account_create', {
      p_username: username, p_hash: hashPassword(password),
      p_display_name: display_name || username, p_role: createRole,
      p_org_id: finalOrgId,
      p_caps: caps || null, p_account_type: account_type || 'permanent',
      p_actor_role: actor.role,
      p_org_short_code: org_short_code || null
    });
    if (error) return dbFail(error, '创建失败');
    if (data && data.error) {
      if (data.error === 'username_exists')    return fail(30410, '用户名已存在');
      if (data.error === 'role_too_high')      return fail(10403, '不能创建比自己层级高的账号');
      if (data.error === 'org_code_not_found') return fail(30424, '单位缩写代码不存在');
      if (data.error === 'org_code_mismatch')  return fail(30425, '单位缩写代码与所选单位不一致');
      return fail(30410, data.error);
    }
    return ok({ ok: true, id: data && data.id });
  }
  // PUT：需 org_manage；不可修改比自己层级高的账号；密码哈希后入库
  // 阶段 A.5 第二步：权限收紧——不能改成比自己层级高的角色；不能把账号移到别的单位（superadmin/admin 除外）
  if (path.startsWith(`${API_PREFIX}/accounts/`) && method === 'PUT') {
    if (!actor.caps || actor.caps.org_manage !== true) return fail(10403, '无权限');
    const id = parseInt(path.split('/')[3], 10);
    if (!Number.isFinite(id)) return fail(20400, '缺少账号 ID');
    const b = body || {};
    // 权限收紧：拉取目标账号当前 role/org_id 做越权校验（Node 侧裁决，明确报错不静默改写）
    const tgt = await db.from('accounts').select('role, org_id, status').eq('id', id).single();
    if (tgt.error || !tgt.data) return fail(30409, '账号不存在');
    const newRole = b.role || tgt.data.role;
    // 不能改成比自己层级高的角色（数值越小层级越高）
    if (ROLE_LEVEL[newRole] < ROLE_LEVEL[actor.role]) {
      return fail(10403, '不能修改为比自己层级高的角色');
    }
    // 不能把账号移到别的单位（superadmin/admin 除外）
    if (b.org_id != null && b.org_id !== tgt.data.org_id) {
      if (!(actor.role === 'superadmin' || actor.role === 'admin')) {
        return fail(10403, '无权将该账号移到其他单位');
      }
    }
    const patch = {};
    ['display_name', 'role', 'org_id', 'caps', 'account_type', 'status'].forEach((k) => {
      if (k in b) {
        if (k === 'org_id') patch[k] = (b[k] != null ? b[k] : null);
        else if (k === 'caps') patch[k] = b[k] || null;
        else if (k === 'status') patch[k] = b[k] || 'active';
        else patch[k] = (b[k] === undefined ? null : b[k]);
      }
    });
    if (patch.password) { patch.password_hash = hashPassword(patch.password); delete patch.password; } // 绝不明文入库
    const { data, error } = await rpc('rid_account_update', { p_id: id, p_patch: patch, p_actor_role: actor.role, p_actor_id: actor.account_id });
    if (error) return dbFail(error, '修改失败');
    if (data && data.error) {
      if (data.error === 'not_found') return fail(30409, '账号不存在');
      if (data.error === 'role_too_high') return fail(10403, '不能修改比自己层级高的账号');
      if (data.error === 'cannot_change_self_role_or_disable') return fail(30409, '不能修改自己的角色或禁用自己');
      return fail(30409, data.error);
    }
    return ok({ ok: true });
  }
  // DELETE：需 org_manage；不能删自己/超级管理员/层级不低于自己的账号
  if (path.startsWith(`${API_PREFIX}/accounts/`) && method === 'DELETE') {
    if (!actor.caps || actor.caps.org_manage !== true) return fail(10403, '无权限');
    const id = parseInt(path.split('/')[3], 10);
    if (!Number.isFinite(id)) return fail(20400, '缺少账号 ID');
    const { data, error } = await rpc('rid_account_delete', { p_id: id, p_actor_id: actor.account_id, p_actor_role: actor.role });
    if (error) return dbFail(error, '删除失败');
    if (data && data.error) {
      if (data.error === 'not_found') return fail(30409, '账号不存在');
      if (data.error === 'cannot_delete_self') return fail(30409, '不能删除自己');
      if (data.error === 'cannot_delete_superadmin') return fail(30409, '不能删除超级管理员');
      if (data.error === 'role_too_high') return fail(10403, '不能删除层级不低于自己的账号');
      return fail(30409, data.error);
    }
    return ok({ ok: true });
  }

  // 审计日志（A）
  if (path === `${API_PREFIX}/audit` && method === 'GET') {
    if (!(actor.role === 'admin' || actor.role === 'superadmin')) return fail(10403, '无权限');
    const filters = { from: query.from, to: query.to, action: query.action };
    const page = { page: query.page ? parseInt(query.page, 10) : 1, page_size: query.page_size ? parseInt(query.page_size, 10) : 20 };
    const { data, error } = await rpc('rid_audit_list', { p_filters: filters, p_page: page });
    if (error) return dbFail(error, '查询失败');
    return ok(data);
  }

  // 修改系统配置（A）
  if (path === `${API_PREFIX}/settings` && method === 'PUT') {
    if (!(actor.role === 'admin' || actor.role === 'superadmin')) return fail(10403, '无权限');
    const { key, value } = body || {};
    if (!key) return fail(20400, '缺少 key');
    const { error } = await rpc('rid_setting_put', { p_key: key, p_value: value === undefined || value === null ? '' : String(value), p_actor_id: actor.account_id });
    if (error) return dbFail(error, '保存失败');
    return ok({ ok: true });
  }

  // 手动清理过期数据（A）
  if (path === `${API_PREFIX}/settings/purge` && method === 'POST') {
    if (!(actor.role === 'admin' || actor.role === 'superadmin')) return fail(10403, '无权限');
    if (!(body && body.confirm)) return fail(20400, '缺少 confirm');
    const s = await db.from('sys_settings').select('key,value');
    const map = {}; (s.data || []).forEach(r => map[r.key] = r.value);
    const { data, error } = await rpc('rid_purge_expired', { p_retention_days: parseInt(map.record_retention_days || '180', 10), p_batch_size: parseInt(map.purge_batch_size || '5000', 10) });
    if (error) return dbFail(error, '清理失败');
    return ok(data);
  }

  return fail(20400, '未知接口', 404);
}

exports.main = async (event, context) => {
  try {
    const method = (event.httpMethod || 'GET').toUpperCase();
    let path = event.path || event.pathname || '';
    let query = event.queryString || event.queryStringParameters || {};
    // 网关可能把查询串拼在 path 里（?a=1&b=2），或放在 rawQuery/rawQueryString
    if (path.includes('?')) {
      const qi = path.indexOf('?');
      query = { ...Object.fromEntries(new URLSearchParams(path.slice(qi + 1))), ...query };
      path = path.slice(0, qi);
    }
    const rawQs = event.rawQuery || event.rawQueryString || '';
    if (typeof rawQs === 'string' && rawQs) {
      query = { ...Object.fromEntries(new URLSearchParams(rawQs)), ...query };
    }
    const headers = (event.headers || {});
    let body = event.body;
    if (typeof body === 'string' && body) {
      try { body = JSON.parse(body); } catch { /* 非 JSON，保持原样 */ }
    }
    return await handle(method, path, query, headers, body);
  } catch (e) {
    return json({ code: 50500, message: '服务器内部错误' }, 500);
  }
};
