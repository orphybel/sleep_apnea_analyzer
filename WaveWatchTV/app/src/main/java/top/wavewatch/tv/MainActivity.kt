package top.wavewatch.tv

import android.annotation.SuppressLint
import android.os.Bundle
import android.os.SystemClock
import android.text.InputType
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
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
    private lateinit var siteStore: SiteStore

    private var customView: View? = null
    private var customViewCallback: WebChromeClient.CustomViewCallback? = null

    private var desktopMode = false
    private var lastBackPressMs = 0L

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContentView(R.layout.activity_main)

        root = findViewById(R.id.cursorLayout)
        webView = findViewById(R.id.webView)
        videoContainer = findViewById(R.id.videoContainer)
        hintBar = findViewById(R.id.hintBar)

        siteStore = SiteStore(this).apply { load() }

        configureWebView()

        // The WebView must stay focusable so tapping a text field brings up the
        // on-screen keyboard (search boxes, logins). The cursor still owns the
        // D-pad because CursorLayout consumes those keys before the WebView.
        webView.isFocusable = true
        webView.isFocusableInTouchMode = true

        root.webView = webView
        root.onMenu = { showMenu() }
        root.onExit = { confirmExit() }
        root.requestFocus()

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState)
        } else {
            webView.loadUrl(siteStore.defaultUrl())
        }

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
        val items = listOf(
            getString(R.string.menu_address),
            getString(R.string.menu_sites),
            getString(R.string.menu_add_current),
            getString(R.string.menu_set_default),
            getString(R.string.menu_home),
            getString(R.string.menu_reload),
            getString(R.string.menu_toggle_desktop),
            getString(R.string.menu_config_path),
            getString(R.string.menu_exit)
        ).toTypedArray()

        AlertDialog.Builder(this)
            .setTitle(R.string.menu_title)
            .setItems(items) { dialog, which ->
                when (which) {
                    0 -> promptAddress()
                    1 -> showSites()
                    2 -> promptAddCurrent()
                    3 -> setCurrentAsDefault()
                    4 -> webView.loadUrl(siteStore.defaultUrl())
                    5 -> webView.reload()
                    6 -> toggleDesktopMode()
                    7 -> showConfigPath()
                    8 -> finish()
                }
                dialog.dismiss()
            }
            .show()
    }

    /** Free-text field: a URL is opened directly; anything else is a web search. */
    private fun promptAddress() {
        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setText(webView.url ?: "")
            setSelection(text.length)
            setSingleLine()
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_address)
            .setView(input)
            .setPositiveButton(R.string.action_go) { d, _ ->
                val text = input.text.toString().trim()
                if (text.isNotEmpty()) webView.loadUrl(toUrlOrSearch(text))
                d.dismiss()
            }
            .setNegativeButton(R.string.action_cancel, null)
            .show()
        focusForKeyboard(input)
    }

    private fun showSites() {
        val sites = siteStore.sites
        if (sites.isEmpty()) {
            toast(getString(R.string.toast_no_sites))
            return
        }
        val names = sites.mapIndexed { i, s ->
            if (i == siteStore.defaultIndex) "★ ${s.name}" else s.name
        }.toTypedArray()

        AlertDialog.Builder(this)
            .setTitle(R.string.menu_sites)
            .setItems(names) { d, which ->
                webView.loadUrl(sites[which].url)
                d.dismiss()
            }
            .setNeutralButton(R.string.action_manage) { d, _ ->
                d.dismiss()
                manageSites()
            }
            .show()
    }

    /** Long list with a delete affordance for on-device management. */
    private fun manageSites() {
        val sites = siteStore.sites
        val names = sites.map { it.name }.toTypedArray()
        AlertDialog.Builder(this)
            .setTitle(R.string.manage_title)
            .setItems(names) { d, which ->
                d.dismiss()
                AlertDialog.Builder(this)
                    .setTitle(sites[which].name)
                    .setMessage(sites[which].url)
                    .setPositiveButton(R.string.action_set_default) { dd, _ ->
                        siteStore.setDefaultByUrl(sites[which].url)
                        toast(getString(R.string.toast_default_set))
                        dd.dismiss()
                    }
                    .setNegativeButton(R.string.action_delete) { dd, _ ->
                        siteStore.remove(which)
                        toast(getString(R.string.toast_deleted))
                        dd.dismiss()
                    }
                    .setNeutralButton(R.string.action_cancel, null)
                    .show()
            }
            .show()
    }

    private fun promptAddCurrent() {
        val url = webView.url ?: return
        val nameInput = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT
            setText(webView.title?.take(40) ?: SiteStore.hostOf(url))
            setSelection(text.length)
            setSingleLine()
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_add_current)
            .setMessage(url)
            .setView(nameInput)
            .setPositiveButton(R.string.action_save) { d, _ ->
                siteStore.addOrUpdate(nameInput.text.toString(), url, makeDefault = false)
                toast(getString(R.string.toast_added))
                d.dismiss()
            }
            .setNegativeButton(R.string.action_cancel, null)
            .show()
        focusForKeyboard(nameInput)
    }

    private fun setCurrentAsDefault() {
        val url = webView.url
        if (url.isNullOrEmpty()) return
        siteStore.setDefaultByUrl(url)
        toast(getString(R.string.toast_default_set))
    }

    private fun showConfigPath() {
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_config_path)
            .setMessage(getString(R.string.config_path_message, siteStore.configPath))
            .setPositiveButton(android.R.string.ok, null)
            .show()
    }

    private fun toUrlOrSearch(text: String): String {
        val looksLikeUrl = text.contains("://") ||
            (!text.contains(' ') && text.contains('.'))
        return if (looksLikeUrl) {
            SiteStore.normalize(text)
        } else {
            "https://www.google.com/search?q=" + android.net.Uri.encode(text)
        }
    }

    private fun focusForKeyboard(view: EditText) {
        view.requestFocus()
        view.post {
            val imm = getSystemService(INPUT_METHOD_SERVICE)
                    as? android.view.inputmethod.InputMethodManager
            imm?.showSoftInput(view, android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT)
        }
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
