/**
 * Mowria Fashion (MFB) - External Client-Side Application Core
 */

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

function inventoryApp() {
    return {
        darkMode: window.MFBTheme ? window.MFBTheme.isDark() : localStorage.getItem('theme') !== 'light',
        currentView: 'grid',
        showAddModal: false,
        showEditModal: false,
        showPreviewModal: false,
        showDeleteModal: false,
        showScannerModal: false,
        showProfileModal: false,
        showMobileSidebar: false,
        html5QrCodeScanner: null,

        toast: {
            show: false,
            message: '',
            type: 'success',
            timer: null
        },

        editData: {},
        previewData: {},
        deleteData: {},

        init() {
            if (window.MFBTheme) {
                this.darkMode = window.MFBTheme.isDark();
            } else if (this.darkMode) {
                document.documentElement.classList.add('dark');
            } else {
                document.documentElement.classList.remove('dark');
            }
        },

        showToast(message, type = 'success') {
            if (this.toast.timer) clearTimeout(this.toast.timer);
            this.toast.message = message;
            this.toast.type = type;
            this.toast.show = true;
            this.toast.timer = setTimeout(() => {
                this.toast.show = false;
            }, 3000);
        },

        toggleTheme() {
            if (window.MFBTheme) {
                this.darkMode = window.MFBTheme.toggle();
            } else {
                this.darkMode = !this.darkMode;
                if (this.darkMode) {
                    document.documentElement.classList.add('dark');
                    localStorage.setItem('theme', 'dark');
                } else {
                    document.documentElement.classList.remove('dark');
                    localStorage.setItem('theme', 'light');
                }
            }
            this.$nextTick(() => {
                if (typeof window.renderDashboardCharts === 'function') {
                    window.renderDashboardCharts();
                }
            });
        },

        openScannerModal() {
            this.showScannerModal = true;
            this.$nextTick(() => {
                lucide.createIcons();
                try {
                    this.html5QrCodeScanner = new Html5Qrcode("reader");
                    const config = { fps: 10, qrbox: { width: 250, height: 250 } };
                    this.html5QrCodeScanner.start(
                        { facingMode: "environment" },
                        config,
                        (decodedText) => {
                            this.closeScannerModal();
                            const searchInput = document.getElementById('main-search-input');
                            if (searchInput) {
                                searchInput.value = decodedText;
                                document.getElementById('filter-form').submit();
                            }
                        },
                        () => {}
                    ).catch(err => {
                        console.warn("Camera scanner start warning:", err);
                    });
                } catch (e) {
                    console.error("Scanner init error:", e);
                }
            });
        },

        closeScannerModal() {
            if (this.html5QrCodeScanner) {
                try {
                    this.html5QrCodeScanner.stop().then(() => {
                        this.html5QrCodeScanner.clear();
                    });
                } catch (e) {}
            }
            this.showScannerModal = false;
        },

        showSaleModal: false,
        showReturnModal: false,
        showCameraModal: false,
        cameraTargetInputId: null,
        cameraStream: null,
        cameraFacingMode: 'environment',

        saleFormData: {
            productId: '',
            size: 'm',
            quantity: 1,
            unitPrice: '',
            notes: ''
        },

        returnFormData: {
            productId: '',
            size: 'm',
            quantity: 1,
            refundPrice: '',
            notes: ''
        },

        addCategorySelection: 'T-Shirt',
        addCustomCategory: '',
        editCustomCategory: '',

        openAddModal() {
            this.showAddModal = true;
            this.addCategorySelection = 'T-Shirt';
            this.addCustomCategory = '';
            this.$nextTick(() => {
                const catElem = document.querySelector('select[name="category"]');
                if (catElem) {
                    this.addCategorySelection = catElem.value;
                }
                lucide.createIcons();
                this.autoGenerateSku();
            });
        },

        async autoGenerateSku() {
            const catElem = document.querySelector('select[name="category"]');
            const customElem = document.querySelector('input[name="custom_category"]');
            const colElem = document.querySelector('input[name="colour"]');
            const codeElem = document.querySelector('input[name="code"]');
            if (!codeElem) return;

            let category = catElem ? catElem.value : 'T-Shirt';
            let customCategory = customElem ? customElem.value.trim() : '';

            const colour = colElem ? colElem.value.trim() : '';

            try {
                let url = `/api/generate-sku/?category=${encodeURIComponent(category)}&colour=${encodeURIComponent(colour)}`;
                if (category === 'Other' && customCategory) {
                    url += `&custom_category=${encodeURIComponent(customCategory)}`;
                }
                const response = await fetch(url);
                if (response.ok) {
                    const data = await response.json();
                    if (data.sku) {
                        codeElem.value = data.sku;
                    }
                }
            } catch (err) {
                console.error("Auto SKU generation error:", err);
            }
        },

        openSaleModal(productId = '', defaultPrice = '') {
            this.saleFormData = {
                productId: productId || '',
                size: 'm',
                quantity: 1,
                unitPrice: defaultPrice || '',
                notes: ''
            };
            this.showSaleModal = true;
            this.$nextTick(() => lucide.createIcons());
        },

        openReturnModal(productId = '', defaultPrice = '') {
            this.returnFormData = {
                productId: productId || '',
                size: 'm',
                quantity: 1,
                refundPrice: defaultPrice || '',
                notes: ''
            };
            this.showReturnModal = true;
            this.$nextTick(() => lucide.createIcons());
        },

        // Direct Mobile & Webcam Live Camera Capture
        async openCamera(targetInputId) {
            this.cameraTargetInputId = targetInputId;
            this.showCameraModal = true;
            this.$nextTick(async () => {
                lucide.createIcons();
                await this.startCameraStream();
            });
        },

        async startCameraStream() {
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                alert('Camera API is not supported on this browser or requires a secure context (HTTPS or http://localhost / http://127.0.0.1).');
                this.closeCamera();
                return;
            }

            try {
                if (this.cameraStream) {
                    this.cameraStream.getTracks().forEach(t => t.stop());
                }

                // First attempt: try with facingMode preference
                let stream = null;
                try {
                    stream = await navigator.mediaDevices.getUserMedia({
                        video: {
                            facingMode: { ideal: this.cameraFacingMode }
                        },
                        audio: false
                    });
                } catch (firstErr) {
                    // Second attempt: general fallback with plain video: true (ideal for desktop webcams)
                    console.warn('FacingMode camera failed, falling back to basic video constraint:', firstErr);
                    stream = await navigator.mediaDevices.getUserMedia({
                        video: true,
                        audio: false
                    });
                }

                this.cameraStream = stream;
                const videoEl = document.getElementById('camera-stream-video');
                if (videoEl) {
                    videoEl.srcObject = this.cameraStream;
                    await videoEl.play().catch(e => console.warn('Video play error:', e));
                }
            } catch (err) {
                console.error('Camera stream error:', err);
                let message = 'Could not access the camera.\n\n';
                if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
                    message += 'Permission was denied. Please click the camera icon in your browser address bar to allow camera access, then try again.';
                } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
                    message += 'No camera device was detected on your computer/phone.';
                } else if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
                    message += 'Camera is currently in use by another application (e.g. Zoom, Teams, or another tab).';
                } else {
                    message += (err.message || 'Please check your browser permissions or use the file upload option.');
                }
                alert(message);
                this.closeCamera();
            }
        },

        async switchCameraFacing() {
            this.cameraFacingMode = this.cameraFacingMode === 'environment' ? 'user' : 'environment';
            await this.startCameraStream();
        },

        snapPhoto() {
            const videoEl = document.getElementById('camera-stream-video');
            const canvasEl = document.getElementById('camera-stream-canvas');
            if (!videoEl || !canvasEl) return;

            canvasEl.width = videoEl.videoWidth || 640;
            canvasEl.height = videoEl.videoHeight || 480;
            const ctx = canvasEl.getContext('2d');
            ctx.drawImage(videoEl, 0, 0, canvasEl.width, canvasEl.height);

            canvasEl.toBlob((blob) => {
                if (!blob) return;
                const file = new File([blob], `garment_photo_${Date.now()}.jpg`, { type: 'image/jpeg' });
                const dataTransfer = new DataTransfer();
                dataTransfer.items.add(file);

                const targetInput = document.getElementById(this.cameraTargetInputId);
                if (targetInput) {
                    targetInput.files = dataTransfer.files;
                    // Trigger preview visual if present
                    const previewText = document.getElementById(this.cameraTargetInputId + '-status');
                    if (previewText) {
                        previewText.innerText = `Captured: ${file.name} (${Math.round(file.size / 1024)} KB)`;
                    }
                }
                this.closeCamera();
            }, 'image/jpeg', 0.92);
        },

        closeCamera() {
            if (this.cameraStream) {
                this.cameraStream.getTracks().forEach(t => t.stop());
                this.cameraStream = null;
            }
            this.showCameraModal = false;
        },

        openEditModal(data) {
            this.editData = { ...data };
            this.showEditModal = true;
            this.$nextTick(() => lucide.createIcons());
        },

        openPreviewModal(data) {
            this.previewData = { ...data };
            this.showPreviewModal = true;
            this.$nextTick(() => lucide.createIcons());
        },

        openDeleteModal(id, code, name) {
            this.deleteData = { id, code, name };
            this.showDeleteModal = true;
            this.$nextTick(() => lucide.createIcons());
        },

        openProfileModal() {
            this.showProfileModal = true;
            this.$nextTick(() => lucide.createIcons());
        },

        async adjustSize(productId, size, delta) {
            const csrftoken = getCookie('csrftoken');
            try {
                const response = await fetch(`/product/${productId}/adjust-size/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrftoken
                    },
                    body: JSON.stringify({ size, delta })
                });

                const res = await response.json();
                if (response.ok && res.success) {
                    // Update Card View elements
                    const cardValEl = document.getElementById(`stock-val-${productId}-${size}`);
                    if (cardValEl) cardValEl.innerText = res.new_size_qty;

                    const cardTotalEl = document.getElementById(`card-total-${productId}`);
                    if (cardTotalEl) cardTotalEl.innerText = res.total_quantity;

                    const cardStockVal = document.getElementById(`card-val-${productId}`);
                    if (cardStockVal) cardStockVal.innerText = '৳' + Math.round(res.stock_value);

                    // Update Status Badge (Card View)
                    const badgeEl = document.getElementById(`badge-status-${productId}`);
                    if (badgeEl) {
                        if (res.stock_status === 'In Stock') {
                            badgeEl.innerHTML = `<span class="px-2.5 py-1 rounded-md text-xs font-bold bg-emerald-500/95 text-white shadow-sm flex items-center gap-1"><span class="w-1.5 h-1.5 rounded-full bg-white"></span> In Stock</span>`;
                        } else if (res.stock_status === 'Low Stock') {
                            badgeEl.innerHTML = `<span class="px-2.5 py-1 rounded-md text-xs font-bold bg-amber-500/95 text-slate-950 shadow-sm flex items-center gap-1"><span class="w-1.5 h-1.5 rounded-full bg-slate-950"></span> Low Stock</span>`;
                        } else {
                            badgeEl.innerHTML = `<span class="px-2.5 py-1 rounded-md text-xs font-bold bg-rose-600/95 text-white shadow-sm flex items-center gap-1"><span class="w-1.5 h-1.5 rounded-full bg-white"></span> Out of Stock</span>`;
                        }
                    }

                    // Update List View elements if present
                    const listSizeEl = document.getElementById(`list-${size}-${productId}`);
                    if (listSizeEl) listSizeEl.innerText = res.new_size_qty;

                    const listTotalEl = document.getElementById(`list-total-${productId}`);
                    if (listTotalEl) listTotalEl.innerText = res.total_quantity;

                    const listValEl = document.getElementById(`list-val-${productId}`);
                    if (listValEl) listValEl.innerText = '৳' + Math.round(res.stock_value);

                    const listBadgeEl = document.getElementById(`list-badge-${productId}`);
                    if (listBadgeEl) {
                        if (res.stock_status === 'In Stock') {
                            listBadgeEl.innerHTML = `<span class="px-2.5 py-0.5 rounded text-[11px] font-bold bg-emerald-50 text-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-500/30">In Stock</span>`;
                        } else if (res.stock_status === 'Low Stock') {
                            listBadgeEl.innerHTML = `<span class="px-2.5 py-0.5 rounded text-[11px] font-bold bg-amber-50 text-amber-600 dark:bg-amber-500/20 dark:text-amber-400 border border-amber-200 dark:border-amber-500/30">Low Stock</span>`;
                        } else {
                            listBadgeEl.innerHTML = `<span class="px-2.5 py-0.5 rounded text-[11px] font-bold bg-rose-50 text-rose-600 dark:bg-rose-500/20 dark:text-rose-400 border border-rose-200 dark:border-rose-500/30">Out of Stock</span>`;
                        }
                    }

                    // Live-update Top Dashboard KPIs & Size Distribution
                    if (res.kpis) {
                        const setEl = (id, text) => {
                            const el = document.getElementById(id);
                            if (el) el.innerText = text;
                        };
                        setEl('kpi-total-in-stock', res.kpis.total_in_stock_units);
                        setEl('kpi-size-total-units', res.kpis.total_in_stock_units);
                        setEl('kpi-net-sales-revenue', '৳' + Math.round(res.kpis.net_sales_revenue));
                        setEl('kpi-total-units-sold', res.kpis.total_units_sold);
                        setEl('kpi-expected-profit', '৳' + Math.round(res.kpis.total_expected_profit));
                        setEl('kpi-expected-profit-hero', '৳' + Math.round(res.kpis.total_expected_profit));
                        setEl('kpi-total-stock-value', '৳' + Math.round(res.kpis.total_stock_value));
                        setEl('kpi-low-stock-count', res.kpis.low_stock_count);
                        setEl('kpi-avg-margin', res.kpis.overall_avg_margin + '%');
                        setEl('kpi-projected-roi', res.kpis.projected_roi + '%');
                    }

                    if (res.size_distribution) {
                        ['s', 'm', 'l', 'xl', 'xxl'].forEach((sz) => {
                            const el = document.getElementById(`kpi-size-${sz}`);
                            if (el && res.size_distribution[sz] !== undefined) {
                                el.innerText = res.size_distribution[sz];
                            }
                        });
                        if (typeof window.updateSizeBarChart === 'function') {
                            window.updateSizeBarChart(res.size_distribution);
                        }
                    }

                    // Update Preview data if open for this product
                    if (this.previewData && this.previewData.id == productId) {
                        this.previewData['size_' + size] = res.new_size_qty;
                        this.previewData.total_qty = res.total_quantity;
                        this.previewData.stock_value = res.stock_value;
                        this.previewData.expected_profit = res.expected_profit;
                    }

                    const actionLabel = delta > 0 ? `Restocked +${delta}` : `Sold ${Math.abs(delta)}`;
                    this.showToast(`${actionLabel} (Size ${size.toUpperCase()}) • Total: ${res.total_quantity} pcs`, 'success');
                } else {
                    this.showToast(res.error || 'Failed to adjust stock', 'error');
                }
            } catch (err) {
                console.error('Error updating size stock:', err);
                this.showToast('Network error while updating stock.', 'error');
            }
        }
    };
}

// Global Chart.js instances (re-rendered on theme switch, live-updated on stock clicks)
const mfbCharts = { sales: null, category: null, size: null };
let mfbChartDataCache = null;

function getChartData() {
    if (mfbChartDataCache) return mfbChartDataCache;
    const el = document.getElementById('mfb-chart-data');
    if (!el) return null;
    try {
        mfbChartDataCache = JSON.parse(el.textContent);
        return mfbChartDataCache;
    } catch (e) {
        return null;
    }
}

window.renderDashboardCharts = function () {
    if (typeof Chart === 'undefined') return;
    const data = getChartData();
    if (!data) return;

    const isDark = document.documentElement.classList.contains('dark');
    const textColor = isDark ? '#94a3b8' : '#475569';
    const gridColor = isDark ? 'rgba(51, 65, 85, 0.45)' : 'rgba(226, 232, 240, 0.8)';

    // 1. 14-Day Sales & Returns Trend Chart
    const salesCanvas = document.getElementById('salesTrendChart');
    if (salesCanvas && data.sales_trend) {
        if (mfbCharts.sales) mfbCharts.sales.destroy();
        mfbCharts.sales = new Chart(salesCanvas, {
            type: 'line',
            data: {
                labels: data.sales_trend.labels,
                datasets: [
                    {
                        label: 'Sales (৳)',
                        data: data.sales_trend.sales,
                        borderColor: '#10b981',
                        backgroundColor: 'rgba(16, 185, 129, 0.14)',
                        fill: true,
                        tension: 0.35,
                        pointRadius: 2.5,
                        borderWidth: 2
                    },
                    {
                        label: 'Returns (৳)',
                        data: data.sales_trend.returns,
                        borderColor: '#f59e0b',
                        backgroundColor: 'rgba(245, 158, 11, 0.10)',
                        fill: true,
                        tension: 0.35,
                        pointRadius: 2,
                        borderWidth: 2
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: true,
                        position: 'bottom',
                        labels: { color: textColor, boxWidth: 10, font: { size: 10 } }
                    }
                },
                scales: {
                    x: { ticks: { color: textColor, font: { size: 9 }, maxTicksLimit: 7 }, grid: { display: false } },
                    y: { beginAtZero: true, ticks: { color: textColor, font: { size: 9 } }, grid: { color: gridColor } }
                }
            }
        });
    }

    // 2. Category Valuation Donut Chart
    const catCanvas = document.getElementById('categoryDonutChart');
    if (catCanvas && data.categories) {
        if (mfbCharts.category) mfbCharts.category.destroy();
        const palette = ['#2563eb', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#06b6d4', '#f43f5e'];
        mfbCharts.category = new Chart(catCanvas, {
            type: 'doughnut',
            data: {
                labels: data.categories.map(c => c.name),
                datasets: [{
                    data: data.categories.map(c => c.valuation),
                    backgroundColor: data.categories.map((_, i) => palette[i % palette.length]),
                    borderWidth: isDark ? 2 : 1,
                    borderColor: isDark ? '#0f172a' : '#ffffff'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '62%',
                plugins: {
                    legend: {
                        position: 'right',
                        labels: { color: textColor, boxWidth: 10, font: { size: 10 } }
                    }
                }
            }
        });
    }

    // 3. Size Distribution Bar Chart
    const sizeCanvas = document.getElementById('sizeBarChart');
    if (sizeCanvas && data.size_distribution) {
        if (mfbCharts.size) mfbCharts.size.destroy();
        const sd = data.size_distribution;
        mfbCharts.size = new Chart(sizeCanvas, {
            type: 'bar',
            data: {
                labels: ['S', 'M', 'L', 'XL', '2XL'],
                datasets: [{
                    label: 'Units In-Stock',
                    data: [sd.s || 0, sd.m || 0, sd.l || 0, sd.xl || 0, sd.xxl || 0],
                    backgroundColor: ['#3b82f6', '#6366f1', '#0ea5e9', '#10b981', '#f59e0b'],
                    borderRadius: 6,
                    maxBarThickness: 32
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { ticks: { color: textColor, font: { size: 11, weight: 'bold' } }, grid: { display: false } },
                    y: { beginAtZero: true, ticks: { color: textColor, font: { size: 10 }, precision: 0 }, grid: { color: gridColor } }
                }
            }
        });
    }
};

window.updateSizeBarChart = function (sizeDistribution) {
    if (mfbChartDataCache) {
        mfbChartDataCache.size_distribution = sizeDistribution;
    }
    if (mfbCharts.size && sizeDistribution) {
        mfbCharts.size.data.datasets[0].data = [
            sizeDistribution.s || 0,
            sizeDistribution.m || 0,
            sizeDistribution.l || 0,
            sizeDistribution.xl || 0,
            sizeDistribution.xxl || 0
        ];
        mfbCharts.size.update('none');
    }
};

// Client-Side Image Compression (speeds up mobile uploads & saves Cloudinary quota)
function compressImageFile(file, maxDim = 1400, quality = 0.84) {
    return new Promise((resolve) => {
        if (!file || !file.type.startsWith('image/') || file.size < 450 * 1024) {
            resolve(file);
            return;
        }
        const img = new Image();
        const url = URL.createObjectURL(file);
        img.onload = () => {
            URL.revokeObjectURL(url);
            let { width, height } = img;
            if (width > maxDim || height > maxDim) {
                if (width > height) {
                    height = Math.round((height * maxDim) / width);
                    width = maxDim;
                } else {
                    width = Math.round((width * maxDim) / height);
                    height = maxDim;
                }
            }
            const canvas = document.createElement('canvas');
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, width, height);
            canvas.toBlob((blob) => {
                if (!blob || blob.size >= file.size) {
                    resolve(file);
                    return;
                }
                const baseName = file.name.replace(/\.[^.]+$/, '');
                resolve(new File([blob], `${baseName}.jpg`, { type: 'image/jpeg' }));
            }, 'image/jpeg', quality);
        };
        img.onerror = () => {
            URL.revokeObjectURL(url);
            resolve(file);
        };
        img.src = url;
    });
}

document.addEventListener('DOMContentLoaded', () => {
    if (window.lucide) lucide.createIcons();
    window.renderDashboardCharts();

    // Register PWA Service Worker
    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/sw.js').catch(() => {});
    }

    // Auto-compress large garment photos on file selection
    document.querySelectorAll('input[type="file"][accept*="image"]').forEach((input) => {
        input.addEventListener('change', async (e) => {
            const file = e.target.files && e.target.files[0];
            if (!file || file.size < 450 * 1024) return;
            const origKB = Math.round(file.size / 1024);
            const compressed = await compressImageFile(file);
            if (compressed && compressed.size < file.size) {
                const dt = new DataTransfer();
                dt.items.add(compressed);
                e.target.files = dt.files;
                const newKB = Math.round(compressed.size / 1024);
                const statusEl = document.getElementById(input.id + '-status');
                if (statusEl) {
                    statusEl.innerText = `Optimized: ${origKB} KB → ${newKB} KB`;
                }
            }
        });
    });
});

