package de.notiz2paper.app.ui

import android.graphics.Bitmap
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import de.notiz2paper.app.daten.SyncBox
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

/** Öffnet ein PDF mit dem eingebauten PdfRenderer (rendert Seite für Seite, nie gleichzeitig). */
class PdfDatei(datei: File) {
    private val fd = ParcelFileDescriptor.open(datei, ParcelFileDescriptor.MODE_READ_ONLY)
    private val renderer = PdfRenderer(fd)
    private val sperre = Mutex()
    val seiten: Int = renderer.pageCount
    val groessen: List<Pair<Int, Int>> = (0 until seiten).map { i -> renderer.openPage(i).use { it.width to it.height } }

    suspend fun seite(i: Int, breitePx: Int): ImageBitmap = sperre.withLock {
        withContext(Dispatchers.IO) {
            renderer.openPage(i).use { p ->
                val b = breitePx.coerceIn(200, 2600)
                val h = (b.toFloat() * p.height / p.width).toInt()
                val bmp = Bitmap.createBitmap(b, h, Bitmap.Config.ARGB_8888)
                bmp.eraseColor(android.graphics.Color.WHITE)
                p.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                bmp.asImageBitmap()
            }
        }
    }

    fun schliessen() {
        runCatching { renderer.close() }
        runCatching { fd.close() }
    }
}

/**
 * Zeigt alle Seiten eines PDFs untereinander. ``onTipp(seite, xPt, yPt)`` meldet Tipps in PDF-Punkten
 * (Ursprung oben links); ``markierung`` umrahmt einen Bereich (z. B. den gewählten Block).
 */
@Composable
fun PdfAnsicht(
    datei: File,
    modifier: Modifier = Modifier,
    zoom: Float = 1f,
    markierung: SyncBox? = null,
    zustand: LazyListState = rememberLazyListState(),
    onTipp: ((Int, Double, Double) -> Unit)? = null,
) {
    val pdf = remember(datei.path, datei.lastModified()) { runCatching { PdfDatei(datei) }.getOrNull() }
    DisposableEffect(pdf) { onDispose { pdf?.schliessen() } }
    if (pdf == null) {
        Text("PDF lässt sich nicht öffnen.", Modifier.padding(16.dp))
        return
    }
    LaunchedEffect(markierung) {
        markierung?.let { zustand.animateScrollToItem((it.seite - 1).coerceIn(0, pdf.seiten - 1)) }
    }
    BoxWithConstraints(modifier.background(Color(0xFFE0E3E8))) {
        val dichte = LocalDensity.current
        val breiteDp = maxWidth * zoom
        val breitePx = with(dichte) { breiteDp.toPx() }.toInt()
        Box(Modifier.fillMaxSize().horizontalScroll(rememberScrollState(), enabled = zoom > 1f)) {
            LazyColumn(Modifier.width(breiteDp), state = zustand, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                itemsIndexed(pdf.groessen) { i, (bPt, hPt) ->
                    var bild by remember(i, breitePx) { mutableStateOf<ImageBitmap?>(null) }
                    LaunchedEffect(i, breitePx) { bild = pdf.seite(i, breitePx) }
                    Box(Modifier.fillMaxWidth().aspectRatio(bPt.toFloat() / hPt).background(Color.White)
                        .pointerInput(i, onTipp) {
                            if (onTipp != null) detectTapGestures { o ->
                                onTipp(i + 1, o.x / size.width * bPt.toDouble(), o.y / size.height * hPt.toDouble())
                            }
                        }) {
                        bild?.let { Image(it, "Seite ${i + 1}", Modifier.fillMaxSize(), contentScale = ContentScale.FillBounds) }
                        val m = markierung
                        if (m != null && m.seite == i + 1) {
                            Canvas(Modifier.fillMaxSize()) {
                                val s = size.width / bPt
                                drawRect(Color(0x332E75B6), Offset((m.x * s).toFloat() - 6, (m.y * s).toFloat() - 4),
                                    Size(((m.b.coerceAtLeast(30.0)) * s).toFloat() + 12, ((m.h.coerceAtLeast(10.0)) * s).toFloat() + 8))
                                drawRect(Hellblau, Offset((m.x * s).toFloat() - 6, (m.y * s).toFloat() - 4),
                                    Size(((m.b.coerceAtLeast(30.0)) * s).toFloat() + 12, ((m.h.coerceAtLeast(10.0)) * s).toFloat() + 8),
                                    style = Stroke(3f))
                            }
                        }
                    }
                }
            }
        }
    }
}
