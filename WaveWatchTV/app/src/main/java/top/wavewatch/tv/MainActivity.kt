package top.wavewatch.tv

import android.annotation.SuppressLint
import android.os.Bundle
import android.os.SystemClock
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity

class MainActivity : AppCompatActivity() {

    private lateinit var root: CursorLayout
    private lateinit var webView: WebView
    private lateinit var videoContainer: FrameLayout
    private lateinit var hintBar: TextView

    private var customView: View? = null
    private var customViewCallback: WebChromeClient.CustomViewCallback? = null

    private var desktopMode = false
    private var lastBackPressMs = 0L

    private val homeUrl: String by lazy { getString(R.string.home_url) }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContentView(R.layout.activity_main)

        root = findViewById(R.id.cursorLayout)
        webView = findViewById(R.id.webView)
        videoContainer = findViewById(R.id.videoContainer)
        hintBar = findViewById(R.id.hintBar)

        configureWebView()

        // The cursor owns directional input; keep the WebView out of the focus race.
        webView.isFocusable = false
        webView.isFocusableInTouchMode = false

        root.webView = webView
        root.onMenu = { showMenu() }
        root.onExit = { confirmExit() }
        root.requestFocus()

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState)
        } else {
            webView.loadUrl(homeUrl)
        }

        // Hide the on-screen hint after a few seconds.
        hintBar.postDelayed({ fadeOut(hintBar) }, 6000)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureWebView() {
        val s = webView.settings
        s.javaScriptEnabled = true
        s.domStorageEnabled = true
        s.databaseEnabled = true
        s.mediaPlaybackRequiresUserGesture = false
        s.loadWithOverviewMode = true
        s.useWideViewPort = true
        s.builtInZoomControls = false
        s.displayZoomControls = false
        s.cacheMode = WebSettings.LOAD_DEFAULT
        s.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
        s.setSupportMultipleWindows(false)
        s.javaScriptCanOpenWindowsAutomatically = true

        applyUserAgent()

        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true)

        webView.isVerticalScrollBarEnabled = true
        webView.isHorizontalScrollBarEnabled = false
        webView.setBackgroundColor(0xFF000000.toInt())

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView,
                request: WebResourceRequest
            ): Boolean {
                val url = request.url.toString()
                // Keep everything inside the app unless it's an external scheme.
                return if (url.startsWith("http://") || url.startsWith("https://")) {
                    false
                } else {
                    true // ignore mailto:, intent:, etc. rather than crashing
                }
            }

            override fun onPageFinished(view: WebView, url: String?) {
                super.onPageFinished(view, url)
                root.resetCursor()
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowCustomView(view: View, callback: CustomViewCallback) {
                if (customView != null) {
                    callback.onCustomViewHidden()
                    return
                }
                customView = view
                customViewCallback = callback
                videoContainer.addView(
                    view,
                    FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT
                    )
                )
                videoContainer.visibility = View.VISIBLE
                webView.visibility = View.GONE
            }

            override fun onHideCustomView() {
                val view = customView ?: return
                videoContainer.removeView(view)
                videoContainer.visibility = View.GONE
                webView.visibility = View.VISIBLE
                customView = null
                customViewCallback?.onCustomViewHidden()
                customViewCallback = null
            }
        }
    }

    private fun applyUserAgent() {
        val s = webView.settings
        s.userAgentString = if (desktopMode) {
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) " +
                "Chrome/124.0.0.0 Safari/537.36"
        } else {
            null // default WebView UA
        }
    }

    // ---------------------------------------------------------------------
    // Options menu
    // ---------------------------------------------------------------------

    private fun showMenu() {
        val items = arrayOf(
            getString(R.string.menu_reload),
            getString(R.string.menu_home),
            getString(R.string.menu_back),
            getString(R.string.menu_forward),
            getString(R.string.menu_toggle_desktop),
            getString(R.string.menu_exit)
        )
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_title)
            .setItems(items) { dialog, which ->
                when (which) {
                    0 -> webView.reload()
                    1 -> webView.loadUrl(homeUrl)
                    2 -> if (webView.canGoBack()) webView.goBack()
                        else toast(getString(R.string.toast_no_history))
                    3 -> if (webView.canGoForward()) webView.goForward()
                    4 -> toggleDesktopMode()
                    5 -> finish()
                }
                dialog.dismiss()
            }
            .show()
    }

    private fun toggleDesktopMode() {
        desktopMode = !desktopMode
        applyUserAgent()
        webView.reload()
        toast(
            if (desktopMode) getString(R.string.toast_desktop_on)
            else getString(R.string.toast_desktop_off)
        )
    }

    private fun confirmExit() {
        val now = SystemClock.uptimeMillis()
        if (now - lastBackPressMs < 2500) {
            finish()
        } else {
            lastBackPressMs = now
            toast(getString(R.string.press_back_again))
        }
    }

    // ---------------------------------------------------------------------
    // Lifecycle
    // ---------------------------------------------------------------------

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    override fun onPause() {
        super.onPause()
        webView.onPause()
    }

    override fun onResume() {
        super.onResume()
        webView.onResume()
        root.requestFocus()
    }

    override fun onDestroy() {
        (webView.parent as? ViewGroup)?.removeView(webView)
        webView.destroy()
        super.onDestroy()
    }

    private fun fadeOut(view: View) {
        view.animate().alpha(0f).setDuration(400).withEndAction {
            view.visibility = View.GONE
        }.start()
    }

    private fun toast(msg: String) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
    }
}
