/**
 * Mowria Fashion (MFB) - External Login Script
 */

function loginApp() {
    return {
        darkMode: window.MFBTheme ? window.MFBTheme.isDark() : localStorage.getItem('theme') !== 'light',
        email: '',
        password: '',
        setQuickAccount(em, pwd) {
            this.email = em;
            this.password = pwd;
        }
    };
}

document.addEventListener('DOMContentLoaded', () => {
    if (window.lucide) {
        lucide.createIcons();
    }
});
