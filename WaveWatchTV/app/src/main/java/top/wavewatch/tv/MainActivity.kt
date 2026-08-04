package top.wavewatch.tv

import android.annotation.SuppressLint
import android.os.Bundle
import android.os.Message
import android.os.SystemClock
import android.text.InputType
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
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
    private lateinit var videoContainer: FrameLayout
    private lateinit var hintBar: TextView
    private lateinit var siteStore: SiteStore

    /** Open tabs. tabs[0] is the main window; extra tabs are pop-ups. */
    private val tabs = mutableListOf<WebView>()
    private lateinit var currentTab: WebView
    private val keyboardBridge = KeyboardBridge()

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
        videoContainer = findViewById(R.id.videoContainer)
        hintBar = findViewById(R.id.hintBar)

        siteStore = SiteStore(this).apply { load() }

        val main: WebView = findViewById(R.id.webView)
        configureWebView(main)
        tabs.add(main)
        currentTab = main

        root.onMenu = { showMenu() }
        root.onBack = { handleBack() }
        root.webView = main
        root.requestFocus()

        if (savedInstanceState != null) {
            main.restoreState(savedInstanceState)
        } else {
            main.loadUrl(siteStore.defaultUrl())
        }

        hintBar.postDelayed({ fadeOut(hintBar) }, 6000)
    }

    // ---------------------------------------------------------------------
    // WebView configuration (shared by the main window and pop-up tabs)
    // ---------------------------------------------------------------------

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureWebView(wv: WebView) {
        val s = wv.settings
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
        // Let the site open pop-ups so we can host them as closable tabs.
        s.setSupportMultipleWindows(true)
        s.javaScriptCanOpenWindowsAutomatically = true
        s.userAgentString = if (desktopMode) DESKTOP_UA else null

        wv.isFocusable = true
        wv.isFocusableInTouchMode = true
        wv.isVerticalScrollBarEnabled = true
        wv.isHorizontalScrollBarEnabled = false
        wv.setBackgroundColor(0xFF000000.toInt())
        wv.addJavascriptInterface(keyboardBridge, "AndroidKeyboard")

        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(wv, true)

        wv.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView,
                request: WebResourceRequest
            ): Boolean {
                val url = request.url.toString()
                return !(url.startsWith("http://") || url.startsWith("https://"))
            }

            override fun onPageFinished(view: WebView, url: String?) {
                super.onPageFinished(view, url)
                view.evaluateJavascript(JS_KEYBOARD, null)
                if (view === currentTab) root.resetCursor()
            }
        }

        wv.webChromeClient = object : WebChromeClient() {
            override fun onCreateWindow(
                view: WebView,
                isDialog: Boolean,
                isUserGesture: Boolean,
                resultMsg: Message
            ): Boolean {
                if (tabs.size >= MAX_TABS) return false // stop runaway ad pop-ups
                val child = createTab()
                val transport = resultMsg.obj as WebView.WebViewTransport
                transport.webView = child
                resultMsg.sendToTarget()
                toast(getString(R.string.toast_tab_opened))
                showHint()
                return true
            }

            override fun onCloseWindow(window: WebView) {
                closeTab(window)
            }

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
                currentTab.visibility = View.GONE
            }

            override fun onHideCustomView() {
                val view = customView ?: return
                videoContainer.removeView(view)
                videoContainer.visibility = View.GONE
                currentTab.visibility = View.VISIBLE
                customView = null
                customViewCallback?.onCustomViewHidden()
                customViewCallback = null
            }
        }
    }

    // ---------------------------------------------------------------------
    // Tab management
    // ---------------------------------------------------------------------

    private fun createTab(): WebView {
        val tab = WebView(this)
        configureWebView(tab)
        root.addView(
            tab,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )
        tabs.add(tab)
        setTopTab(tab)
        return tab
    }

    private fun setTopTab(tab: WebView) {
        tabs.forEach { it.visibility = if (it === tab) View.VISIBLE else View.GONE }
        currentTab = tab
        root.webView = tab
        // Keep overlays above the web content, cursor on top of everything.
        videoContainer.bringToFront()
        hintBar.bringToFront()
        root.resetCursor()
    }

    /** Removes a tab. Returns true if a pop-up tab was actually closed. */
    private fun closeTab(tab: WebView): Boolean {
        val index = tabs.indexOf(tab)
        if (index <= 0) return false // never close the main window (index 0)
        tabs.removeAt(index)
        root.removeView(tab)
        runCatching {
            tab.stopLoading()
            tab.loadUrl("about:blank")
            tab.removeJavascriptInterface("AndroidKeyboard")
            tab.destroy()
        }
        setTopTab(tabs.last())
        return true
    }

    private fun handleBack() {
        when {
            tabs.size > 1 -> {
                // A pop-up/ad tab is open: close it and return to the page that
                // opened it, with its state intact.
                closeTab(currentTab)
            }
            currentTab.canGoBack() -> currentTab.goBack()
            else -> confirmExit()
        }
    }

    // ---------------------------------------------------------------------
    // On-screen keyboard bridge
    // ---------------------------------------------------------------------

    inner class KeyboardBridge {
        @JavascriptInterface
        fun show() {
            currentTab.post {
                currentTab.requestFocus()
                imm().showSoftInput(currentTab, InputMethodManager.SHOW_IMPLICIT)
            }
        }

        @JavascriptInterface
        fun hide() {
            currentTab.post {
                imm().hideSoftInputFromWindow(currentTab.windowToken, 0)
            }
        }
    }

    private fun imm(): InputMethodManager =
        getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager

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
            getString(R.string.menu_close_tab),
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
                    4 -> currentTab.loadUrl(siteStore.defaultUrl())
                    5 -> currentTab.reload()
                    6 -> if (!closeTab(currentTab)) toast(getString(R.string.toast_no_tab))
                    7 -> toggleDesktopMode()
                    8 -> showConfigPath()
                    9 -> finish()
                }
                dialog.dismiss()
            }
            .show()
    }

    private fun promptAddress() {
        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setText(currentTab.url ?: "")
            setSelection(text.length)
            setSingleLine()
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_address)
            .setView(input)
            .setPositiveButton(R.string.action_go) { d, _ ->
                val text = input.text.toString().trim()
                if (text.isNotEmpty()) currentTab.loadUrl(toUrlOrSearch(text))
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
                currentTab.loadUrl(sites[which].url)
                d.dismiss()
            }
            .setNeutralButton(R.string.action_manage) { d, _ ->
                d.dismiss()
                manageSites()
            }
            .show()
    }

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
        val url = currentTab.url ?: return
        val nameInput = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT
            setText(currentTab.title?.take(40) ?: SiteStore.hostOf(url))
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
        val url = currentTab.url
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
            imm().showSoftInput(view, InputMethodManager.SHOW_IMPLICIT)
        }
    }

    private fun toggleDesktopMode() {
        desktopMode = !desktopMode
        val ua = if (desktopMode) DESKTOP_UA else null
        tabs.forEach { it.settings.userAgentString = ua }
        currentTab.reload()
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

    private fun showHint() {
        hintBar.animate().cancel()
        hintBar.alpha = 1f
        hintBar.visibility = View.VISIBLE
        hintBar.postDelayed({ fadeOut(hintBar) }, 5000)
    }

    // ---------------------------------------------------------------------
    // Lifecycle
    // ---------------------------------------------------------------------

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        tabs.firstOrNull()?.saveState(outState)
    }

    override fun onPause() {
        super.onPause()
        tabs.forEach { it.onPause() }
    }

    override fun onResume() {
        super.onResume()
        tabs.forEach { it.onResume() }
        root.requestFocus()
    }

    override fun onDestroy() {
        tabs.forEach { tab ->
            (tab.parent as? ViewGroup)?.removeView(tab)
            runCatching { tab.destroy() }
        }
        tabs.clear()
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

    companion object {
        private const val MAX_TABS = 6

        private const val DESKTOP_UA =
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) " +
                "Chrome/124.0.0.0 Safari/537.36"

        // Injected into every page: shows/hides the TV keyboard when an editable
        // element gains or loses focus (WebView does not do this on its own).
        private const val JS_KEYBOARD = """
            (function(){
              if (window.__wwKbd) return; window.__wwKbd = true;
              function editable(el){
                if(!el) return false;
                var t=(el.tagName||'').toLowerCase();
                if(t==='input'){
                  var ty=(el.getAttribute('type')||'text').toLowerCase();
                  return ['text','search','email','url','password','tel','number','']
                    .indexOf(ty)>=0;
                }
                return t==='textarea' || el.isContentEditable===true;
              }
              document.addEventListener('focusin', function(e){
                try{ if(editable(e.target)) AndroidKeyboard.show();
                     else AndroidKeyboard.hide(); }catch(x){}
              }, true);
              document.addEventListener('focusout', function(e){
                try{ AndroidKeyboard.hide(); }catch(x){}
              }, true);
            })();
        """
    }
}
