package ir.hesabix.ion

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import ir.hesabix.ion.speech.DictationSession
import ir.hesabix.ion.speech.DictationStartException
import ir.hesabix.ion.speech.GoogleDictation
import ir.hesabix.ion.speech.S3
import java.io.File
import java.util.concurrent.Executors

class MainActivity : FlutterActivity() {
    private val apkInstallerChannel = "ir.hesabix.ion/apk_installer"
    private val keepAliveChannel = "ir.hesabix.ion/run_keepalive"
    private val dictationChannel = "ir.hesabix.ion/google_dictation"
    private val dictationEventsChannel = "ir.hesabix.ion/google_dictation/events"
    private val dictationExecutor = Executors.newSingleThreadExecutor()
    private var dictationSession: DictationSession? = null
    private var dictationSink: EventChannel.EventSink? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        S3.watchNetwork(applicationContext)
        EventChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            dictationEventsChannel,
        ).setStreamHandler(
            object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    dictationSink = events
                }

                override fun onCancel(arguments: Any?) {
                    dictationSink = null
                }
            },
        )
        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            dictationChannel,
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "start" -> {
                    val language = call.argument<String>("language") ?: "en-US"
                    dictationExecutor.execute {
                        try {
                            dictationSession?.cancel()
                            val session = DictationSession(
                                language,
                                object : DictationSession.Listener {
                                    override fun onPartial(text: String) {
                                        emitDictation("partial", text)
                                    }

                                    override fun onFinal(text: String) {
                                        emitDictation("final", text)
                                    }

                                    override fun onLevel(level: Double) {
                                        emitDictation("level", level.toString())
                                    }

                                    override fun onError(code: String, message: String) {
                                        emitDictation("error", message, code)
                                    }

                                    override fun onEnded() {
                                        emitDictation("ended", null)
                                    }
                                },
                            )
                            dictationSession = session
                            session.start()
                            runOnUiThread { result.success(null) }
                        } catch (e: Exception) {
                            dictationSession = null
                            val code = (e as? DictationStartException)?.code ?: "STT"
                            runOnUiThread {
                                result.error(
                                    code,
                                    e.message ?: e.javaClass.simpleName,
                                    null,
                                )
                            }
                        }
                    }
                }
                "stop" -> {
                    dictationExecutor.execute {
                        try {
                            dictationSession?.stop()
                        } finally {
                            dictationSession = null
                            runOnUiThread { result.success(null) }
                        }
                    }
                }
                "cancel" -> {
                    dictationExecutor.execute {
                        try {
                            dictationSession?.cancel()
                        } finally {
                            dictationSession = null
                            runOnUiThread { result.success(null) }
                        }
                    }
                }
                "transcribe" -> {
                    val pcm = call.argument<ByteArray>("pcm")
                    val language = call.argument<String>("language") ?: "en-US"
                    if (pcm == null || pcm.isEmpty()) {
                        result.error("ARG", "pcm required", null)
                        return@setMethodCallHandler
                    }
                    dictationExecutor.execute {
                        val outcome =
                            GoogleDictation.transcribe(pcm, language, packageName)
                        runOnUiThread {
                            outcome.fold(
                                onSuccess = { result.success(it) },
                                onFailure = { e ->
                                    result.error(
                                        "STT",
                                        e.message ?: e.javaClass.simpleName,
                                        null,
                                    )
                                },
                            )
                        }
                    }
                }
                else -> result.notImplemented()
            }
        }
        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            keepAliveChannel,
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "start" -> {
                    val title = call.argument<String>("title") ?: "Ion"
                    val body = call.argument<String>("body") ?: ""
                    startKeepAlive(title, body)
                    result.success(null)
                }
                "stop" -> {
                    stopService(Intent(this, RunKeepAliveService::class.java))
                    result.success(null)
                }
                "isIgnoringBatteryOptimizations" -> {
                    result.success(isIgnoringBatteryOptimizations())
                }
                else -> result.notImplemented()
            }
        }
        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            apkInstallerChannel,
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "canRequestPackageInstalls" -> {
                    result.success(
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            packageManager.canRequestPackageInstalls()
                        } else {
                            true
                        },
                    )
                }
                "openInstallPermissionSettings" -> {
                    try {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            val intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES).apply {
                                data = Uri.parse("package:$packageName")
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            startActivity(intent)
                        }
                        result.success(null)
                    } catch (e: Exception) {
                        result.error("SETTINGS", e.message, null)
                    }
                }
                "installApk" -> {
                    val path = call.argument<String>("filePath")
                    if (path.isNullOrBlank()) {
                        result.error("ARG", "filePath required", null)
                        return@setMethodCallHandler
                    }
                    try {
                        installApk(path)
                        result.success(true)
                    } catch (e: Exception) {
                        result.error("INSTALL", e.message, null)
                    }
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun emitDictation(type: String, text: String?, code: String? = null) {
        val payload = hashMapOf<String, Any>("type" to type)
        if (text != null) payload["text"] = text
        if (code != null) payload["code"] = code
        runOnUiThread {
            val sink = dictationSink
            if (sink == null) {
                android.util.Log.w("IonDictation", "drop $type: no event sink")
            } else {
                sink.success(payload)
            }
        }
    }

    private fun startKeepAlive(title: String, body: String) {
        val intent = Intent(this, RunKeepAliveService::class.java).apply {
            putExtra(RunKeepAliveService.EXTRA_TITLE, title)
            putExtra(RunKeepAliveService.EXTRA_BODY, body)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(intent)
        } else {
            startService(intent)
        }
    }

    private fun isIgnoringBatteryOptimizations(): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return true
        val pm = getSystemService(POWER_SERVICE) as PowerManager
        return pm.isIgnoringBatteryOptimizations(packageName)
    }

    private fun installApk(path: String) {
        val file = File(path)
        if (!file.exists()) {
            throw IllegalArgumentException("APK file not found: $path")
        }
        val shareFile = fileForProvider(file)
        val uri = FileProvider.getUriForFile(
            this,
            "$packageName.fileprovider",
            shareFile,
        )
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        startActivity(intent)
    }

    private fun fileForProvider(file: File): File {
        return try {
            FileProvider.getUriForFile(this, "$packageName.fileprovider", file)
            file
        } catch (_: IllegalArgumentException) {
            val staged = File(cacheDir, "apk_install/${file.name}")
            staged.parentFile?.mkdirs()
            file.copyTo(staged, overwrite = true)
            staged
        }
    }
}
