package com.findrid.app

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.findrid.app.ui.*
import com.findrid.app.ui.theme.FindRidTheme
import com.findrid.app.ui.theme.LocalRidColors
import com.findrid.app.vm.MainViewModel

class MainActivity : ComponentActivity() {

    private var vmRef: MainViewModel? = null

    private val permLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        if (grants[Manifest.permission.ACCESS_FINE_LOCATION] == true) {
            vmRef?.startLocationUpdates()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        setContent {
            val vm: MainViewModel = viewModel()
            vmRef = vm
            val settings by vm.settings.collectAsState()
            val toastMsg by vm.toast.collectAsState()
            val pendingUnboundSn by vm.pendingUnboundBleSn.collectAsState()
            var tab by remember { mutableStateOf(0) }

            LaunchedEffect(Unit) {
                val perms = mutableListOf(
                    Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION
                )
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    perms += Manifest.permission.BLUETOOTH_SCAN
                    perms += Manifest.permission.BLUETOOTH_CONNECT
                }
                permLauncher.launch(perms.toTypedArray())
                vm.startLocationUpdates()
            }

            FindRidTheme(settings.themeMode) {
                val c = LocalRidColors.current
                Scaffold(
                    containerColor = c.bg,
                    bottomBar = {
                        NavigationBar(containerColor = c.card, tonalElevation = 4.dp) {
                            val items = listOf(
                                Triple("无人机", Icons.Default.Flight, 0),
                                Triple("识别模块", Icons.Default.Radar, 1),
                                Triple("扫描记录", Icons.Default.History, 2),
                                Triple("设置", Icons.Default.Settings, 3)
                            )
                            items.forEach { (label, icon, idx) ->
                                NavigationBarItem(
                                    selected = tab == idx,
                                    onClick = { tab = idx },
                                    icon = { Icon(icon, contentDescription = label) },
                                    label = { Text(label, fontSize = 11.sp) }
                                )
                            }
                        }
                    }
                ) { innerPadding ->
                    Box(Modifier.fillMaxSize().padding(bottom = innerPadding.calculateBottomPadding())) {
                        when (tab) {
                            0 -> DroneTab(vm)
                            1 -> ReceiverTab(vm)
                            2 -> RecordsTab(vm)
                            3 -> SettingsTab(vm)
                        }

                        toastMsg?.let { msg ->
                            Box(
                                Modifier
                                    .align(Alignment.TopCenter)
                                    .statusBarsPadding()
                                    .padding(top = 56.dp, start = 24.dp, end = 24.dp)
                                    .clip(RoundedCornerShape(20.dp))
                                    .background(Color(0xE60F172A))
                                    .padding(horizontal = 16.dp, vertical = 9.dp)
                            ) {
                                Text(msg, color = Color.White, fontSize = 12.sp)
                            }
                        }

                        pendingUnboundSn?.let { sn ->
                            AlertDialog(
                                onDismissRequest = { vm.dismissPendingUnboundBle() },
                                title = { Text("发现未绑定的 RID 模块") },
                                text = {
                                    Text(
                                        "当前蓝牙已连上序列号为 $sn 的识别模块。由于 App 已开启「只接收已绑定 RID 信号」，暂不接收其推送数据。是否立即绑定该模块？",
                                        fontSize = 13.sp
                                    )
                                },
                                confirmButton = {
                                    TextButton(onClick = { vm.bindRid(sn) }) { Text("立即绑定") }
                                },
                                dismissButton = {
                                    TextButton(onClick = { vm.dismissPendingUnboundBle() }) { Text("暂不绑定") }
                                }
                            )
                        }
                    }
                }
            }
        }
    }
}
