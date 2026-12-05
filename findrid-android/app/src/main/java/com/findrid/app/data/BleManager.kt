package com.findrid.app.data

import android.annotation.SuppressLint
import android.bluetooth.*
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import com.findrid.app.model.BleCfg
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.Executors

/**
 * 本地 BLE 直连控制器（无需互联网，直接连接 RID-Probe / FindRID 设备）
 * 兼容老版 NUS 串口服务 (6E400001 / TX 6E400003 / RX 6E400002)
 */
@SuppressLint("MissingPermission")
class BleManager(private val ctx: Context) {

    enum class State { IDLE, SCANNING, CONNECTING, CONNECTED, ERROR }

    data class ScannedDevice(val device: BluetoothDevice, val name: String, val rssi: Int)

    private val adapter: BluetoothAdapter? =
        (ctx.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager)?.adapter

    private val _state = MutableStateFlow(State.IDLE)
    val state: StateFlow<State> = _state

    private val _devices = MutableStateFlow<List<ScannedDevice>>(emptyList())
    val devices: StateFlow<List<ScannedDevice>> = _devices

    private val _connectedName = MutableStateFlow<String?>(null)
    val connectedName: StateFlow<String?> = _connectedName

    private val _connectedRssi = MutableStateFlow(-65)
    val connectedRssi: StateFlow<Int> = _connectedRssi

    var onLine: ((String) -> Unit)? = null

    private var gatt: BluetoothGatt? = null
    private var rxChar: BluetoothGattCharacteristic? = null
    private val lineBuf = StringBuilder()
    private val mainHandler = Handler(Looper.getMainLooper())
    private val txExecutor = Executors.newSingleThreadExecutor()

    val isEnabled: Boolean get() = adapter?.isEnabled == true

    private val scanCb = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val d = result.device ?: return
            val name = (result.scanRecord?.deviceName ?: d.name ?: "").trim()
            if (name.isEmpty()) return
            if (!name.startsWith(BleCfg.NAME_PREFIX, true) &&
                !name.startsWith(BleCfg.ALT_PREFIX, true)
            ) return

            val cur = _devices.value.toMutableList()
            val idx = cur.indexOfFirst { it.device.address == d.address }
            val item = ScannedDevice(d, name, result.rssi)
            if (idx >= 0) cur[idx] = item else cur.add(item)
            cur.sortByDescending { it.rssi }
            _devices.value = cur
        }

        override fun onScanFailed(errorCode: Int) {
            _state.value = State.ERROR
        }
    }

    fun startScan(timeoutMs: Long = 10_000L) {
        val sc = adapter?.bluetoothLeScanner ?: run {
            _state.value = State.ERROR
            return
        }
        if (!isEnabled) {
            _state.value = State.ERROR
            return
        }
        _devices.value = emptyList()
        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .build()
        try {
            sc.startScan(null, settings, scanCb)
            _state.value = State.SCANNING
            mainHandler.removeCallbacksAndMessages(null)
            mainHandler.postDelayed({ stopScan() }, timeoutMs)
        } catch (_: SecurityException) {
            _state.value = State.ERROR
        }
    }

    fun stopScan() {
        try {
            adapter?.bluetoothLeScanner?.stopScan(scanCb)
        } catch (_: Exception) {
        }
        if (_state.value == State.SCANNING) _state.value = State.IDLE
    }

    private val gattCb = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                _state.value = State.CONNECTING
                g.requestMtu(BleCfg.MTU)
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                _state.value = State.IDLE
                _connectedName.value = null
                rxChar = null
                try { g.close() } catch (_: Exception) {}
                gatt = null
            }
        }

        override fun onMtuChanged(g: BluetoothGatt, mtu: Int, status: Int) {
            g.discoverServices()
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            val svc = g.getService(BleCfg.SERVICE_UUID) ?: run {
                _state.value = State.ERROR
                return
            }
            rxChar = svc.getCharacteristic(BleCfg.RX_UUID)
            val tx = svc.getCharacteristic(BleCfg.TX_UUID)
            if (tx != null) {
                g.setCharacteristicNotification(tx, true)
                val desc = tx.getDescriptor(UUID.fromString("00002902-0000-1000-8000-00805f9b34fb"))
                if (desc != null) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        g.writeDescriptor(desc, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
                    } else {
                        @Suppress("DEPRECATION")
                        desc.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                        @Suppress("DEPRECATION")
                        g.writeDescriptor(desc)
                    }
                }
            }
            _state.value = State.CONNECTED
            // 连接成功自动校时与查SN、拉取固件历史
            mainHandler.postDelayed({ cmdTime() }, 350)
            mainHandler.postDelayed({ cmdSn() }, 700)
            mainHandler.postDelayed({ cmdHist() }, 1100)
        }

        override fun onCharacteristicChanged(
            g: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray
        ) {
            feed(String(value, Charsets.UTF_8))
        }

        @Deprecated("API < 33")
        override fun onCharacteristicChanged(
            g: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic
        ) {
            @Suppress("DEPRECATION")
            val v = characteristic.value ?: return
            feed(String(v, Charsets.UTF_8))
        }

        override fun onReadRemoteRssi(g: BluetoothGatt?, rssi: Int, status: Int) {
            if (status == BluetoothGatt.GATT_SUCCESS) _connectedRssi.value = rssi
        }
    }

    fun connect(item: ScannedDevice) {
        stopScan()
        disconnect()
        _state.value = State.CONNECTING
        _connectedName.value = item.name
        _connectedRssi.value = item.rssi
        gatt = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            item.device.connectGatt(ctx, false, gattCb, BluetoothDevice.TRANSPORT_LE)
        } else {
            item.device.connectGatt(ctx, false, gattCb)
        }
    }

    fun disconnect() {
        try {
            gatt?.disconnect()
            gatt?.close()
        } catch (_: Exception) {
        }
        gatt = null
        rxChar = null
        _state.value = State.IDLE
        _connectedName.value = null
    }

    private fun feed(chunk: String) {
        lineBuf.append(chunk)
        var nl = lineBuf.indexOf("\n")
        while (nl >= 0) {
            val line = lineBuf.substring(0, nl).trim()
            if (line.isNotEmpty()) onLine?.invoke(line)
            lineBuf.delete(0, nl + 1)
            nl = lineBuf.indexOf("\n")
        }
        if (lineBuf.length > 16384) lineBuf.setLength(0)
    }

    fun send(line: String) {
        val ch = rxChar ?: return
        val bytes = (line + "\n").toByteArray(Charsets.UTF_8)
        txExecutor.execute {
            var off = 0
            while (off < bytes.size) {
                val n = minOf(20, bytes.size - off)
                val slice = bytes.copyOfRange(off, off + n)
                try {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        gatt?.writeCharacteristic(ch, slice, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT)
                    } else {
                        @Suppress("DEPRECATION")
                        ch.value = slice
                        @Suppress("DEPRECATION")
                        gatt?.writeCharacteristic(ch)
                    }
                    Thread.sleep(45)
                } catch (_: Exception) {
                    break
                }
                off += n
            }
        }
    }

    fun cmdTime() = send("""{"cmd":"time","ts":${System.currentTimeMillis()}}""")
    fun cmdSn() = send("""{"cmd":"sn"}""")
    fun cmdHist() = send("""{"cmd":"hist"}""")
    fun cmdStatus() = send("""{"cmd":"status"}""")
    fun cmdHistClear() = send("""{"cmd":"histclear"}""")
    fun cmdCloudCfg(url: String, user: String, pass: String, fallbackUrl: String = "") {
        val o = JSONObject().apply {
            put("cmd", "cloudcfg")
            if (url.isNotBlank()) put("url", url.trim())
            if (fallbackUrl.isNotBlank()) put("url2", fallbackUrl.trim())
            if (user.isNotBlank()) put("user", user.trim())
            if (pass.isNotBlank()) put("pass", pass)
        }
        send(o.toString())
    }
}
