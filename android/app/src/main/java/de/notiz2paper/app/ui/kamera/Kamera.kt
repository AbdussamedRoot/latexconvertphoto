package de.notiz2paper.app.ui.kamera

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.util.Size
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.OptIn
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.ExperimentalGetImage
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.UseCase
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.FlashlightOff
import androidx.compose.material.icons.filled.FlashlightOn
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size as GSize
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import java.io.File
import java.util.concurrent.Executors
import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.sqrt

/** Fragt die Kamera-Erlaubnis an und zeigt den Inhalt erst, wenn sie erteilt ist. */
@Composable
fun MitKameraErlaubnis(inhalt: @Composable () -> Unit) {
    val ctx = LocalContext.current
    var erlaubt by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(ctx, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    val fragen = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { erlaubt = it }
    LaunchedEffect(Unit) { if (!erlaubt) fragen.launch(Manifest.permission.CAMERA) }
    if (erlaubt) {
        inhalt()
    } else {
        Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Für Fotos braucht die App die Kamera.", textAlign = TextAlign.Center)
            Spacer(Modifier.height(12.dp))
            Button(onClick = { fragen.launch(Manifest.permission.CAMERA) }) { Text("Kamera erlauben") }
        }
    }
}

/** Kamera-Vorschau, an die die übergebenen Anwendungsfälle gebunden werden. */
@Composable
private fun KameraVorschau(useCases: List<UseCase>, modifier: Modifier = Modifier, onKamera: (Camera) -> Unit = {}) {
    val ctx = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val vorschau = remember { Preview.Builder().build() }
    val anbieter = remember { ProcessCameraProvider.getInstance(ctx) }
    DisposableEffect(owner) {
        onDispose { runCatching { anbieter.get().unbindAll() } }
    }
    AndroidView(
        modifier = modifier,
        factory = { c ->
            PreviewView(c).apply {
                scaleType = PreviewView.ScaleType.FILL_CENTER
                vorschau.surfaceProvider = surfaceProvider
                anbieter.addListener({
                    val p = anbieter.get()
                    p.unbindAll()
                    runCatching {
                        onKamera(p.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, *(listOf(vorschau) + useCases).toTypedArray()))
                    }
                }, ContextCompat.getMainExecutor(c))
            }
        },
    )
}

// ------------------------------------------------------------------ Live-Prüfung

/** Helligkeit (0–255) und Schärfe (Laplace-Varianz) aus dem Y-Kanal, grob abgetastet. */
private fun messen(img: ImageProxy): Pair<Double, Double> {
    val ebene = img.planes[0]
    val buf = ebene.buffer
    val rs = ebene.rowStride
    val w = img.width
    val h = img.height
    val s = maxOf(1, w / 240)
    var summe = 0L
    var n = 0
    var y = 0
    while (y < h) {
        var x = 0
        while (x < w) { summe += buf.get(y * rs + x).toInt() and 0xFF; n++; x += s }
        y += s
    }
    val t = maxOf(1, w / 640)
    var m = 0.0
    var q = 0.0
    var k = 0
    y = h / 4
    while (y < 3 * h / 4) {
        var x = w / 4
        while (x < 3 * w / 4) {
            fun p(xx: Int, yy: Int) = (buf.get(yy * rs + xx).toInt() and 0xFF).toDouble()
            val lap = 4 * p(x, y) - p(x - t, y) - p(x + t, y) - p(x, y - t) - p(x, y + t)
            m += lap; q += lap * lap; k++
            x += 2 * t
        }
        y += 2 * t
    }
    val mittel = m / maxOf(1, k)
    return summe.toDouble() / maxOf(1, n) to (q / maxOf(1, k) - mittel * mittel)
}

/** Neigung des Handys gegenüber „flach von oben“ in Grad (null, wenn kein Sensor). */
@Composable
private fun rememberNeigung(): Float? {
    val ctx = LocalContext.current
    var grad by remember { mutableStateOf<Float?>(null) }
    DisposableEffect(Unit) {
        val sm = ctx.getSystemService(Context.SENSOR_SERVICE) as SensorManager
        val sensor = sm.getDefaultSensor(Sensor.TYPE_GRAVITY) ?: sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        val l = object : SensorEventListener {
            override fun onSensorChanged(e: SensorEvent) {
                val (x, y, z) = Triple(e.values[0], e.values[1], e.values[2])
                val betrag = sqrt(x * x + y * y + z * z)
                if (betrag > 1f) grad = Math.toDegrees(acos((abs(z) / betrag).toDouble().coerceIn(-1.0, 1.0))).toFloat()
            }
            override fun onAccuracyChanged(s: Sensor?, a: Int) {}
        }
        if (sensor != null) sm.registerListener(l, sensor, SensorManager.SENSOR_DELAY_UI)
        onDispose { sm.unregisterListener(l) }
    }
    return grad
}

enum class Rahmen { A4, A5, FREI }

/**
 * Foto-Aufnahme mit Rahmen für das Blatt, Live-Hinweisen (Licht, Schärfe, gerade halten) und Lampe.
 * Fotos werden mit etwa 12 Megapixeln gespeichert (genug für winzige Indizes, nicht zu groß).
 */
@Composable
fun FotoKamera(
    titel: String,
    hinweis: String,
    rahmen: Rahmen = Rahmen.A4,
    onFoto: (File) -> Unit,
    onAbbrechen: () -> Unit,
) {
    val ctx = LocalContext.current
    val analyseThread = remember { Executors.newSingleThreadExecutor() }
    DisposableEffect(Unit) { onDispose { analyseThread.shutdown() } }
    var helligkeit by remember { mutableFloatStateOf(128f) }
    var schaerfe by remember { mutableFloatStateOf(0f) }
    var bestSchaerfe by remember { mutableFloatStateOf(1f) }
    var kamera by remember { mutableStateOf<Camera?>(null) }
    var lampe by remember { mutableStateOf(false) }
    var nimmtAuf by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    val neigung = rememberNeigung()

    val auswahl = remember {
        ResolutionSelector.Builder()
            .setAspectRatioStrategy(AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY)
            .setResolutionStrategy(ResolutionStrategy(Size(4000, 3000), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER))
            .build()
    }
    val aufnahme = remember {
        ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
            .setResolutionSelector(auswahl).setJpegQuality(92).build()
    }
    val analyse = remember {
        ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build().also {
            var letzte = 0L
            it.setAnalyzer(analyseThread) { img ->
                val jetzt = System.currentTimeMillis()
                if (jetzt - letzte > 250) {
                    letzte = jetzt
                    runCatching { messen(img) }.onSuccess { (h, s) ->
                        helligkeit = h.toFloat()
                        schaerfe = s.toFloat()
                        bestSchaerfe = maxOf(bestSchaerfe * 0.995f, s.toFloat())
                    }
                }
                img.close()
            }
        }
    }

    val hinweise = buildList {
        if (helligkeit < 70) add("Zu dunkel – mehr Licht (Fenster, Deckenlampe) oder Lampe antippen")
        if (helligkeit > 235) add("Sehr hell – Spiegelung? Blatt etwas drehen, Blitz/Lampe aus")
        if (schaerfe < bestSchaerfe * 0.45f || schaerfe < 25f) add("Unscharf – ruhig halten, kurz warten")
        if (neigung != null && neigung > 14f) add("Handy gerade über das Blatt halten (parallel)")
    }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        KameraVorschau(listOf(aufnahme, analyse), Modifier.fillMaxSize()) { kamera = it }
        if (rahmen != Rahmen.FREI) BlattRahmen(if (hinweise.isEmpty()) Color(0xFF66BB6A) else Color.White)

        Column(Modifier.fillMaxWidth().statusBarsPadding().padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onAbbrechen) { Icon(Icons.Default.Close, "Abbrechen", tint = Color.White) }
                Text(titel, color = Color.White, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                IconButton(onClick = {
                    lampe = !lampe
                    kamera?.cameraControl?.enableTorch(lampe)
                }) {
                    Icon(if (lampe) Icons.Default.FlashlightOn else Icons.Default.FlashlightOff, "Lampe", tint = Color.White)
                }
            }
            Text(hinweis, color = Color.White, style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.background(Color(0x88000000), RoundedCornerShape(8.dp)).padding(8.dp))
        }

        Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().padding(bottom = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally) {
            val zeile = fehler ?: hinweise.firstOrNull() ?: "Gut so – auslösen"
            Text(zeile, color = if (fehler == null && hinweise.isEmpty()) Color(0xFFA5D6A7) else Color(0xFFFFE082),
                fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center,
                modifier = Modifier.background(Color(0x99000000), RoundedCornerShape(8.dp)).padding(horizontal = 12.dp, vertical = 6.dp))
            Spacer(Modifier.height(16.dp))
            Box(
                Modifier.size(76.dp).border(4.dp, Color.White, CircleShape).padding(6.dp).background(
                    if (nimmtAuf) Color.Gray else Color.White, CircleShape)
                    .clickable(enabled = !nimmtAuf) {
                        nimmtAuf = true
                        val dir = File(ctx.cacheDir, "aufnahmen").apply { mkdirs() }
                        val datei = File(dir, "foto_${System.currentTimeMillis()}.jpg")
                        aufnahme.takePicture(ImageCapture.OutputFileOptions.Builder(datei).build(),
                            ContextCompat.getMainExecutor(ctx), object : ImageCapture.OnImageSavedCallback {
                                override fun onImageSaved(o: ImageCapture.OutputFileResults) {
                                    nimmtAuf = false
                                    if (lampe) kamera?.cameraControl?.enableTorch(false)
                                    onFoto(datei)
                                }
                                override fun onError(e: ImageCaptureException) {
                                    nimmtAuf = false
                                    fehler = "Foto fehlgeschlagen: ${e.message}"
                                }
                            })
                    },
                contentAlignment = Alignment.Center,
            ) { if (nimmtAuf) CircularProgressIndicator(Modifier.size(32.dp)) }
        }
    }
}

@Composable
private fun BlattRahmen(farbe: Color) {
    Canvas(Modifier.fillMaxSize().graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }) {
        val b = size.width * 0.86f
        var h = b * 1.414f
        var bb = b
        if (h > size.height * 0.74f) { h = size.height * 0.74f; bb = h / 1.414f }
        val links = (size.width - bb) / 2
        val oben = (size.height - h) / 2 + size.height * 0.02f
        drawRect(Color(0x66000000))
        drawRoundRect(Color.Transparent, Offset(links, oben), GSize(bb, h), CornerRadius(12f), blendMode = BlendMode.Clear)
        drawRoundRect(farbe, Offset(links, oben), GSize(bb, h), CornerRadius(12f), style = Stroke(width = 4f))
        val e = 46f
        for ((x, y) in listOf(links to oben, links + bb to oben, links to oben + h, links + bb to oben + h)) {
            val dx = if (x == links) e else -e
            val dy = if (y == oben) e else -e
            drawLine(farbe, Offset(x, y), Offset(x + dx, y), strokeWidth = 10f)
            drawLine(farbe, Offset(x, y), Offset(x, y + dy), strokeWidth = 10f)
        }
    }
}

// ------------------------------------------------------------------ QR-Code

/** Scannt QR-Codes und ruft ``onCode`` mit dem Text auf (einmal pro neuem Inhalt). */
@OptIn(ExperimentalGetImage::class)
@Composable
fun QrScanner(modifier: Modifier = Modifier, onCode: (String) -> Unit) {
    val thread = remember { Executors.newSingleThreadExecutor() }
    val scanner = remember {
        BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build())
    }
    DisposableEffect(Unit) { onDispose { scanner.close(); thread.shutdown() } }
    var letzter by remember { mutableStateOf<String?>(null) }
    val analyse = remember {
        ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build().also {
            it.setAnalyzer(thread) { proxy ->
                val bild = proxy.image
                if (bild == null) { proxy.close(); return@setAnalyzer }
                scanner.process(InputImage.fromMediaImage(bild, proxy.imageInfo.rotationDegrees))
                    .addOnSuccessListener { codes ->
                        codes.firstNotNullOfOrNull { c -> c.rawValue }?.let { t ->
                            if (t != letzter) { letzter = t; onCode(t) }
                        }
                    }
                    .addOnCompleteListener { proxy.close() }
            }
        }
    }
    Box(modifier) {
        KameraVorschau(listOf(analyse), Modifier.fillMaxSize())
        Canvas(Modifier.fillMaxSize()) {
            val s = size.minDimension * 0.62f
            drawRoundRect(Color.White, Offset((size.width - s) / 2, (size.height - s) / 2), GSize(s, s), CornerRadius(24f),
                style = Stroke(width = 6f))
        }
    }
}
