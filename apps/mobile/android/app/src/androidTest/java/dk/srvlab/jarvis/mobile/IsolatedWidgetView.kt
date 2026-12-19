package dk.srvlab.jarvis.mobile

import android.content.Context
import android.graphics.Bitmap
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import java.io.ByteArrayInputStream

/** Experimental standalone boundary. Not registered with React Native or enabled in the app. */
internal class IsolatedWidgetView(context: Context) : WebView(context) {
  private var started = false
  private var closed = false
  private var documentRequested = false

  init {
    settings.apply {
      javaScriptEnabled = true
      blockNetworkLoads = true
      allowFileAccess = false
      allowContentAccess = false
      allowFileAccessFromFileURLs = false
      allowUniversalAccessFromFileURLs = false
      domStorageEnabled = false
      databaseEnabled = false
      setGeolocationEnabled(false)
      setSupportMultipleWindows(false)
      javaScriptCanOpenWindowsAutomatically = false
      mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
      cacheMode = WebSettings.LOAD_NO_CACHE
    }
    webChromeClient = WebChromeClient()
    webViewClient = object : WebViewClient() {
      override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true
      @Suppress("DEPRECATION")
      override fun shouldOverrideUrlLoading(view: WebView, url: String) = true
      override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse = emptyResponse()
      @Suppress("DEPRECATION")
      override fun shouldInterceptRequest(view: WebView, url: String): WebResourceResponse = emptyResponse()
      override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
        if (started) { closeView(); return }
        started = true
      }
    }
  }

  private fun emptyResponse() = WebResourceResponse("text/plain", "UTF-8", ByteArrayInputStream(ByteArray(0)))

  fun showDocument(html: String) {
    check(!closed && !documentRequested) { "widget view is unavailable" }
    documentRequested = true
    super.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
  }

  fun closeView() {
    if (closed) return
    closed = true
    stopLoading()
    destroy()
  }
}
