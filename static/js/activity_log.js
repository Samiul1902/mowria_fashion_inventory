/**
 * Mowria Fashion (MFB) - External Activity & Audit Log Script
 */

function activityLogApp() {
    return {
        darkMode: window.MFBTheme ? window.MFBTheme.isDark() : localStorage.getItem('theme') !== 'light',
        toggleTheme() {
            this.darkMode = window.MFBTheme ? window.MFBTheme.toggle() : !this.darkMode;
            this.$nextTick(() => {
                if (window.lucide) lucide.createIcons();
            });
        }
    };
}

document.addEventListener('DOMContentLoaded', () => {
    if (window.lucide) {
        lucide.createIcons();
    }
});
