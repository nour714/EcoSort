/**
 * =========================================================================================
 * مختبر الرؤية الكلاسيكية والتعلم العميق (Classical CV 377 vs VGG16 Lab) - EcoSort
 * =========================================================================================
 * يوفر واجهة أكاديمية تفاعلية متكاملة للمناقشة:
 * 1. استخراج وعرض الـ 377 ميزة كلاسيكية حياً عبر POST /api/cv-features
 *    (Shape 5 + Color Hist 48 + HOG 324) مع 4 مراحل بصرية.
 * 2. عرض جدول ومخطط مقارنة الموديلات من ecosort_cv_features.csv
 *    (Shape 32.02% -> Small CNN 46.79% -> HOG 59.68% -> Color Hist 69.96%
 *     -> Combined CV 70.36% -> VGG16 Transfer 89.04%) مع تقرير F1 لكل فئة.
 * =========================================================================================
 */

class CVDLLabModule {
    constructor({ getActiveFile, onToast } = {}) {
        this.getActiveFile = getActiveFile;
        this.onToast = onToast;
        this.lastCvReport = null;
        this.benchmarksData = null;
        this.isExtracting = false;
        this.activeTab = 'vgg16';

        this.bindEvents();
        this.loadBenchmarks();
    }

    isEnglish() {
        return typeof document !== 'undefined' && document.documentElement && document.documentElement.lang === 'en';
    }

    static escapeHtml(text) {
        const el = document.createElement('div');
        el.textContent = String(text ?? '');
        return el.innerHTML;
    }

    bindEvents() {
        if (typeof document === 'undefined') return;

        // التبديل بين تبويبات المختبر (VGG16 / CV 377 / Benchmarks) + دعم لوحة المفاتيح APG
        const tabButtons = Array.from(document.querySelectorAll('.cvdl-tab-btn'));
        tabButtons.forEach((btn, idx) => {
            btn.addEventListener('click', () => {
                const targetTab = btn.getAttribute('data-cvdl-tab');
                if (targetTab) this.switchTab(targetTab);
            });
            btn.addEventListener('keydown', (e) => {
                const isRtl = document.documentElement.dir === 'rtl';
                const nextKey = isRtl ? 'ArrowLeft' : 'ArrowRight';
                const prevKey = isRtl ? 'ArrowRight' : 'ArrowLeft';
                let nextIdx = null;
                if (e.key === nextKey) nextIdx = (idx + 1) % tabButtons.length;
                else if (e.key === prevKey) nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
                else if (e.key === 'Home') nextIdx = 0;
                else if (e.key === 'End') nextIdx = tabButtons.length - 1;

                if (nextIdx !== null) {
                    e.preventDefault();
                    const nextBtn = tabButtons[nextIdx];
                    const targetTab = nextBtn.getAttribute('data-cvdl-tab');
                    if (targetTab) this.switchTab(targetTab);
                    nextBtn.focus();
                }
            });
        });

        // زر استخراج الـ 377 ميزة كلاسيكية على الصورة الحالية
        const extractBtn = document.getElementById('btn-run-cv-features');
        if (extractBtn) {
            extractBtn.addEventListener('click', () => this.runFeatureExtraction());
        }
    }

    switchTab(tabName) {
        this.activeTab = tabName;
        if (typeof document === 'undefined') return;

        document.querySelectorAll('.cvdl-tab-btn').forEach((btn) => {
            const isMatch = btn.getAttribute('data-cvdl-tab') === tabName;
            btn.classList.toggle('active', isMatch);
            btn.setAttribute('aria-selected', isMatch ? 'true' : 'false');
            btn.setAttribute('tabindex', isMatch ? '0' : '-1');
        });

        document.querySelectorAll('.cvdl-tab-panel').forEach((panel) => {
            const isMatch = panel.getAttribute('data-cvdl-panel') === tabName;
            panel.classList.toggle('hidden', !isMatch);
        });
    }

    reset() {
        this.lastCvReport = null;
        this.isExtracting = false;
        if (typeof document === 'undefined') return;

        const resultsWrap = document.getElementById('cv-features-results');
        const statusElem = document.getElementById('cv-features-status');
        const stagesGrid = document.getElementById('cv-features-stages-grid');
        const metricsGrid = document.getElementById('cv-features-metrics-grid');

        if (resultsWrap) resultsWrap.classList.add('hidden');
        if (statusElem) {
            statusElem.textContent = '';
            statusElem.classList.add('hidden');
        }
        if (stagesGrid) stagesGrid.innerHTML = '';
        if (metricsGrid) metricsGrid.innerHTML = '';
    }

    updateLanguage() {
        if (this.benchmarksData) {
            this.renderBenchmarks(this.benchmarksData);
        }
        if (this.lastCvReport) {
            this.renderCvReport(this.lastCvReport);
        }
    }

    getFallbackBenchmarks() {
        return {
            source_csv: 'ecosort_cv_features.csv',
            methods: [
                { method: 'Shape Only (5)', features: '5', accuracy_pct: 32.02, category: 'cv' },
                { method: 'Small CNN (DL Scratch)', features: 'Auto', accuracy_pct: 46.79, category: 'dl' },
                { method: 'HOG Only (324)', features: '324', accuracy_pct: 59.68, category: 'cv' },
                { method: 'Color Hist Only (48)', features: '48', accuracy_pct: 69.96, category: 'cv' },
                { method: 'Combined CV (377)', features: '377', accuracy_pct: 70.36, category: 'cv' },
                { method: 'VGG16 (DL Transfer)', features: 'Auto', accuracy_pct: 89.04, category: 'dl' },
            ],
            vgg16_report: {
                overall_accuracy: 89.04,
                macro_f1: 88.0,
                weighted_f1: 89.0,
                test_samples: 374,
                per_class: [
                    { class_name: 'cardboard', precision: 88.0, recall: 96.0, f1: 92.0, support: 55 },
                    { class_name: 'glass', precision: 87.0, recall: 82.0, f1: 84.0, support: 65 },
                    { class_name: 'metal', precision: 89.0, recall: 92.0, f1: 90.0, support: 60 },
                    { class_name: 'paper', precision: 95.0, recall: 94.0, f1: 94.0, support: 97 },
                    { class_name: 'plastic', precision: 87.0, recall: 83.0, f1: 85.0, support: 70 },
                    { class_name: 'trash', precision: 82.0, recall: 85.0, f1: 84.0, support: 27 },
                ],
            },
        };
    }

    async loadBenchmarks() {
        try {
            const resp = await fetch('/api/benchmarks');
            if (resp.ok) {
                const data = await resp.json();
                if (data && data.methods && data.methods.length > 0) {
                    this.benchmarksData = data;
                    this.renderBenchmarks(data);
                    return;
                }
            }
        } catch (_) {
            // Static hosting fallback
        }
        this.benchmarksData = this.getFallbackBenchmarks();
        this.renderBenchmarks(this.benchmarksData);
    }

    renderBenchmarks(data) {
        if (typeof document === 'undefined' || !data) return;
        const barsContainer = document.getElementById('cvdl-benchmark-bars');
        const perClassBody = document.getElementById('cvdl-per-class-tbody');
        const isEn = this.isEnglish();

        if (barsContainer && Array.isArray(data.methods)) {
            const sorted = [...data.methods].sort((a, b) => a.accuracy_pct - b.accuracy_pct);
            barsContainer.innerHTML = sorted.map((row) => {
                const isBest = row.method.toLowerCase().includes('vgg16');
                const featLabel = row.features === 'Auto'
                    ? (isEn ? 'Auto (CNN)' : 'تلقائي (CNN)')
                    : `${row.features} ${isEn ? 'feat' : 'ميزة'}`;
                const barClass = isBest ? 'bench-fill-best' : (row.category === 'dl' ? 'bench-fill-dl' : 'bench-fill-cv');
                return `
                    <div class="bench-row ${isBest ? 'bench-row-best' : ''}">
                        <div class="bench-row-meta">
                            <span class="bench-method-name">${CVDLLabModule.escapeHtml(row.method)}</span>
                            <span class="bench-method-stats">
                                <small class="bench-feat-pill">${CVDLLabModule.escapeHtml(featLabel)}</small>
                                <strong>${Number(row.accuracy_pct).toFixed(2)}%</strong>
                            </span>
                        </div>
                        <div class="bench-bar-track">
                            <div class="bench-bar-fill ${barClass}" style="width: ${Math.min(100, Math.max(0, Number(row.accuracy_pct)))}%;"></div>
                        </div>
                    </div>
                `;
            }).join('');
        }

        if (perClassBody && data.vgg16_report && Array.isArray(data.vgg16_report.per_class)) {
            const classNamesAr = {
                cardboard: 'كرتون (Cardboard)',
                glass: 'زجاج (Glass)',
                metal: 'معدن (Metal)',
                paper: 'ورق (Paper)',
                plastic: 'بلاستيك (Plastic)',
                trash: 'مخلفات عامة (Trash)',
            };
            perClassBody.innerHTML = data.vgg16_report.per_class.map((c) => {
                const label = isEn ? c.class_name : (classNamesAr[c.class_name] || c.class_name);
                return `
                    <tr>
                        <td>${CVDLLabModule.escapeHtml(label)}</td>
                        <td>${Number(c.precision).toFixed(0)}%</td>
                        <td>${Number(c.recall).toFixed(0)}%</td>
                        <td><strong>${Number(c.f1).toFixed(0)}%</strong></td>
                        <td>${c.support}</td>
                    </tr>
                `;
            }).join('');
        }
    }

    async runFeatureExtraction() {
        if (this.isExtracting) return;
        const file = typeof this.getActiveFile === 'function' ? this.getActiveFile() : null;
        const isEn = this.isEnglish();
        const statusElem = document.getElementById('cv-features-status');
        const runBtn = document.getElementById('btn-run-cv-features');

        if (!file) {
            if (statusElem) {
                statusElem.textContent = isEn
                    ? 'Upload or capture a waste image first to extract its 377 classical CV features.'
                    : 'ارفع أو التقط صورة مخلفات أولاً لاستخراج الـ 377 ميزة كلاسيكية منها.';
                statusElem.className = 'cvdl-status cvdl-status-warn';
            }
            return;
        }

        this.isExtracting = true;
        if (runBtn) runBtn.disabled = true;
        if (statusElem) {
            statusElem.textContent = isEn
                ? 'Extracting Shape (5) + Color Hist (48) + HOG (324) = 377 features...'
                : 'جارِ استخراج ميزات الشكل (5) + الألوان (48) + HOG (324) = 377 ميزة...';
            statusElem.className = 'cvdl-status cvdl-status-loading';
        }

        try {
            const formData = new FormData();
            formData.append('file', file);
            const resp = await fetch('/api/cv-features', { method: 'POST', body: formData });
            const data = await resp.json();

            if (!resp.ok || !data || data.status !== 'success') {
                throw new Error((data && data.message) || (isEn ? 'Feature extraction failed.' : 'فشل استخراج الميزات الكلاسيكية.'));
            }

            this.lastCvReport = data;
            this.renderCvReport(data);

            if (statusElem) {
                statusElem.textContent = isEn
                    ? `Extracted ${data.total_features} features (Shape ${data.breakdown.shape} + Color ${data.breakdown.color_histogram} + HOG ${data.breakdown.hog}) in ${data.extraction_time_ms} ms.`
                    : `تم استخراج ${data.total_features} ميزة (الشكل ${data.breakdown.shape} + الألوان ${data.breakdown.color_histogram} + HOG ${data.breakdown.hog}) خلال ${data.extraction_time_ms} مللي ثانية.`;
                statusElem.className = 'cvdl-status cvdl-status-ok';
            }
        } catch (err) {
            if (statusElem) {
                statusElem.textContent = err.message || (isEn ? 'Could not extract CV features.' : 'تعذّر استخراج ميزات الرؤية الحاسوبية.');
                statusElem.className = 'cvdl-status cvdl-status-err';
            }
            if (typeof this.onToast === 'function') {
                this.onToast(isEn ? 'CV Extractor Notice' : 'تنبيه مختبر الرؤية', err.message, 'uncertain');
            }
        } finally {
            this.isExtracting = false;
            if (runBtn) runBtn.disabled = false;
        }
    }

    renderCvReport(data) {
        if (typeof document === 'undefined' || !data) return;
        const isEn = this.isEnglish();
        const resultsWrap = document.getElementById('cv-features-results');
        const metricsGrid = document.getElementById('cv-features-metrics-grid');
        const stagesGrid = document.getElementById('cv-features-stages-grid');

        if (resultsWrap) resultsWrap.classList.remove('hidden');

        if (metricsGrid) {
            const s = data.shape_metrics || {};
            const c = data.color_metrics || {};
            const h = data.hog_metrics || {};
            const cards = [
                {
                    label: isEn ? 'Total Vector' : 'إجمالي الميزات',
                    val: `${data.total_features} dims`,
                    sub: `5 + 48 + 324`,
                },
                {
                    label: isEn ? 'Shape Extent / Aspect' : 'نسبة الامتداد / الأبعاد',
                    val: `${s.extent ?? '--'} / ${s.aspect_ratio ?? '--'}`,
                    sub: `Otsu T=${s.otsu_threshold ?? '--'}`,
                },
                {
                    label: isEn ? 'HSV Mean (H, S, V)' : 'متوسط HSV',
                    val: `${c.mean_hue ?? '--'}, ${c.mean_saturation ?? '--'}, ${c.mean_value ?? '--'}`,
                    sub: `48 bins (16×3)`,
                },
                {
                    label: isEn ? 'HOG Dominant Angle' : 'الزاوية السائدة HOG',
                    val: `${h.dominant_angle_deg ?? '--'}°`,
                    sub: `‖v‖₂ = ${h.vector_l2_norm ?? '--'}`,
                },
            ];
            if (data.cv_prediction && data.cv_prediction.class_name) {
                const cp = data.cv_prediction;
                cards.unshift({
                    label: isEn ? 'Live Classical CV (SVM)' : 'تصنيف CV الكلاسيكي (SVM)',
                    val: `${isEn ? cp.material_name_en : cp.material_name_ar}`,
                    sub: `${cp.confidence}% • 377 features`,
                });
            }
            metricsGrid.innerHTML = cards.map((card) => `
                <div class="cvdl-metric-card">
                    <span class="cvdl-metric-lbl">${CVDLLabModule.escapeHtml(card.label)}</span>
                    <strong class="cvdl-metric-val">${CVDLLabModule.escapeHtml(card.val)}</strong>
                    <small class="cvdl-metric-sub">${CVDLLabModule.escapeHtml(card.sub)}</small>
                </div>
            `).join('');
        }

        if (stagesGrid && Array.isArray(data.stages)) {
            stagesGrid.innerHTML = data.stages.map((st) => `
                <figure class="cvdl-stage-card">
                    <img src="${st.image}" alt="${CVDLLabModule.escapeHtml(isEn ? st.title_en : st.title_ar)}" loading="lazy">
                    <figcaption>
                        <strong>${CVDLLabModule.escapeHtml(isEn ? st.title_en : st.title_ar)}</strong>
                        <span>${CVDLLabModule.escapeHtml(isEn ? st.subtitle_en : st.subtitle_ar)}</span>
                    </figcaption>
                </figure>
            `).join('');
        }
    }
}

window.CVDLLabModule = CVDLLabModule;
