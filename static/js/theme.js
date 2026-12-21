/**
 * Mowria Fashion (MFB) - Unified Theme Controller
 * Single source of truth for dark/light mode across all pages.
 */
(function () {
    const STORAGE_KEY = 'theme';

    // Migrate legacy key if present
    const legacy = localStorage.getItem('mfb_theme');
    if (legacy && !localStorage.getItem(STORAGE_KEY)) {
        localStorage.setItem(STORAGE_KEY, legacy === 'dark' ? 'dark' : 'light');
    }
    if (legacy) {
        localStorage.removeItem('mfb_theme');
    }

    function isDark() {
        return localStorage.getItem(STORAGE_KEY) !== 'light';
    }

    function apply(dark) {
        if (dark) {
            document.documentElement.classList.add('dark');
            localStorage.setItem(STORAGE_KEY, 'dark');
        } else {
            document.documentElement.classList.remove('dark');
            localStorage.setItem(STORAGE_KEY, 'light');
        }
        return dark;
    }

    function toggle() {
        return apply(!isDark());
    }

    // Apply immediately in <head> to prevent theme flash
    apply(isDark());

    window.MFBTheme = { isDark, apply, toggle };
})();
