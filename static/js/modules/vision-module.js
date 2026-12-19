/**
 * =========================================================================================
 * وحدة التعرف البصري والتعلم العميق (VGG16 Vision Module) - EcoSort
 * =========================================================================================
 * تتصل بسيرفر الـ Backend (POST /predict) لتشغيل موديل EcoSort_VGG16 Transfer Learning:
 * 1. تصغير واقتصاص مركزي (1:1 <= 448px) مع احترام توجيه EXIF قبل الرفع.
 * 2. إرسال الصورة إلى /predict واستقبال قرار الثقة (confident / uncertain / rejected).
 * 3. استرجاع أعلى 3 احتمالات (Top-3)، الهامش، تحذيرات جودة الصورة، وزمن الاستدلال الحقيقي.
 * 4. دعم الاختيار اليدوي السريع من قاعدة بيانات الخامات (WASTE_DATABASE).
 * =========================================================================================
 */

class VisionModule {
    constructor(onWasteDetectedCallback) {
        this.onWasteDetected = onWasteDetectedCallback;
        this.currentDetection = null;
        this.isProcessing = false;
        this.resolvedApiUrl = null;
    }

    isEnglish() {
        return typeof document !== 'undefined' && document.documentElement && document.documentElement.lang === 'en';
    }

    /**
     * تصغير الصورة مع اقتصاص مركزي 1:1 واحترام اتجاه EXIF لتسريع النقل وتقليل الذاكرة
     */
    async downscaleImage(file, maxDimension = 448, quality = 0.82) {
        if (!file || !(file instanceof Blob)) return file;
        if (file.size && file.size < 60 * 1024) return file;

        const cropAndResize = (source, srcWidth, srcHeight) => {
            let sx = 0;
            let sy = 0;
            let sWidth = srcWidth;
            let sHeight = srcHeight;

            if (srcHeight > 1.15 * srcWidth) {
                sHeight = srcWidth;
                sWidth = srcWidth;
                sy = Math.round((srcHeight - srcWidth) / 2);
            } else if (srcWidth > 1.35 * srcHeight) {
                sWidth = srcHeight;
                sHeight = srcHeight;
                sx = Math.round((srcWidth - srcHeight) / 2);
            }

            const targetDim = Math.min(maxDimension, Math.max(sWidth, sHeight));
            const canvas = document.createElement('canvas');
            canvas.width = targetDim;
            canvas.height = targetDim;
            const ctx = canvas.getContext('2d');
            if (ctx) {
                ctx.imageSmoothingEnabled = true;
                ctx.imageSmoothingQuality = 'high';
                ctx.drawImage(source, sx, sy, sWidth, sHeight, 0, 0, targetDim, targetDim);
            }
            return canvas;
        };

        try {
            let bitmap = null;
            if (typeof createImageBitmap === 'function') {
                try {
                    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
                } catch (_) {
                    bitmap = await createImageBitmap(file).catch(() => null);
                }
            }

            if (bitmap) {
                const canvas = cropAndResize(bitmap, bitmap.width, bitmap.height);
                if (typeof bitmap.close === 'function') bitmap.close();

                return await new Promise((resolve) => {
                    canvas.toBlob((blob) => {
                        if (blob) {
                            const originalName = file.name || 'capture.jpg';
                            const newName = originalName.replace(/\.[^.]+$/, '') + '.jpg';
                            resolve(new File([blob], newName, { type: 'image/jpeg' }));
                        } else {
                            resolve(file);
                        }
                    }, 'image/jpeg', quality);
                });
            }
        } catch (_) {
            // Fall back to returning original file
        }

        return file;
    }

    /**
     * ربط الفئة القادمة من الموديل (TrashNet 6 classes) بسجل الخامة الرسمي في WASTE_DATABASE
     */
    mapBackendClassToWasteItem(className, materialHint = null) {
        const db = window.WASTE_DATABASE || [];
        const cls = String(className || '').trim().toLowerCase();
        const hint = String(materialHint || '').trim().toUpperCase();

        if (cls === 'plastic') {
            if (hint === 'PET') {
                return db.find(w => w.id === 'pet_bottle') || db.find(w => w.id === 'generic_plastic') || db[0];
            }
            if (hint === 'HDPE') {
                return db.find(w => w.id === 'hdpe_container') || db.find(w => w.id === 'generic_plastic') || db[0];
            }
            return db.find(w => w.id === 'generic_plastic') || db[0];
        }

        const directMap = {
            cardboard: 'cardboard_box',
            paper: 'paper_sheet',
            glass: 'glass_bottle',
            metal: 'alu_can',
            trash: 'mixed_trash',
        };

        const targetId = directMap[cls];
        if (targetId) {
            const match = db.find(w => w.id === targetId);
            if (match) return match;
        }

        return db.find(w => w.id === 'mixed_trash') || db[0];
    }

    /**
     * إرسال الصورة إلى نقطة النهاية /predict وتحويل الاستجابة لتنسيق التطبيق الموحّد
     */
    async classifyWithBackend(file) {
        const isEn = this.isEnglish();
        let uploadFile = file;

        if (file && file.size && file.size > 3 * 1024 * 1024) {
            uploadFile = await this.downscaleImage(file, 448, 0.80);
        } else if (file && typeof createImageBitmap === 'function') {
            uploadFile = await this.downscaleImage(file, 448, 0.82);
        }

        const apiUrl = this.resolvedApiUrl || (typeof window !== 'undefined' && window.ECOSORT_API_URL) || '/predict';
        const formData = new FormData();
        formData.append('file', uploadFile);

        let resp;
        try {
            resp = await fetch(apiUrl, { method: 'POST', body: formData });
        } catch (_) {
            throw new Error(
                isEn
                    ? 'Could not reach the classification service. Please check your connection or select the material manually.'
                    : 'تعذّر الاتصال بخدمة التصنيف حالياً. يرجى التحقق من الاتصال أو اختيار الخامة يدوياً.'
            );
        }

        if (resp.status === 413) {
            throw new Error(
                isEn
                    ? 'Uploaded image exceeds the maximum allowed size (4 MB).'
                    : 'حجم الصورة المرفوعة يتجاوز الحد الأقصى المسموح به (4 ميجابايت).'
            );
        }

        let data = null;
        try {
            data = await resp.json();
        } catch (_) {
            throw new Error(
                isEn
                    ? 'Unexpected response from the classification service. Please try again.'
                    : 'استجابة غير متوقعة من خدمة التصنيف. يرجى المحاولة مرة أخرى.'
            );
        }

        if (!resp.ok || !data || data.status !== 'success') {
            const serverMsg = data && data.message ? data.message : null;
            if (resp.status === 503) {
                throw new Error(
                    serverMsg ||
                    (isEn
                        ? 'VGG16 model weights are not loaded on the server yet. You can still inspect 377 CV features or select the material manually.'
                        : 'ملف أوزان موديل VGG16 غير محمّل بعد على الخادم. يمكنك فحص الـ 377 ميزة كلاسيكية أو اختيار الخامة يدوياً.')
                );
            }
            throw new Error(
                serverMsg ||
                (isEn ? 'Failed to classify this image. Please try again.' : 'تعذّر تصنيف هذه الصورة. يرجى المحاولة مرة أخرى.')
            );
        }

        const wasteItem = this.mapBackendClassToWasteItem(data.class_name, data.material);
        const topK = (data.top_k || []).map((k) => {
            const mapped = this.mapBackendClassToWasteItem(k.class_name);
            return {
                className: k.class_name,
                materialId: mapped ? mapped.id : null,
                materialNameAr: k.material_name_ar || (mapped ? mapped.name : k.class_name),
                materialNameEn: k.material_name_en || (mapped ? mapped.nameEn : k.class_name),
                confidence: Number(k.confidence),
                confidenceFormatted: k.confidence_formatted || `${k.confidence}%`,
            };
        });

        return {
            item: wasteItem,
            isPreset: false,
            confidence: Number(data.confidence),
            decision: data.decision || 'confident',
            margin: data.margin != null ? Number(data.margin) : null,
            qualityWarnings: data.quality_warnings || [],
            topK,
            inferenceTimeMs: data.inference_time_ms != null ? Number(data.inference_time_ms) : null,
            modelName: data.model_version || 'EcoSort VGG16 Transfer v3.0',
            texture: data.texture_description_ar || (wasteItem ? wasteItem.textureDescription : ''),
            sourceType: 'vgg16-backend',
            backendData: data,
        };
    }

    /**
     * معالجة صورة مرفوعة أو ملتقطة وتمريرها للتطبيق
     */
    async processUploadedImage(file) {
        this.isProcessing = true;
        try {
            const detection = await this.classifyWithBackend(file);
            if (typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function' && file instanceof Blob) {
                detection.imageUrl = URL.createObjectURL(file);
            }
            this.currentDetection = detection;
            if (typeof this.onWasteDetected === 'function') {
                this.onWasteDetected(detection);
            }
            return detection;
        } finally {
            this.isProcessing = false;
        }
    }

    /**
     * اختيار خامة مرجعية مباشرة من القائمة اليدوية
     */
    selectPreset(wasteId) {
        const db = window.WASTE_DATABASE || [];
        const item = db.find((w) => w.id === wasteId);
        if (!item) return null;

        const detection = {
            item,
            isPreset: true,
            confidence: 100,
            decision: 'confident',
            margin: null,
            qualityWarnings: [],
            topK: [],
            inferenceTimeMs: null,
            modelName: 'Manual Catalog Selection',
            texture: item.textureDescription || '',
            sourceType: 'manual-preset',
        };
        this.currentDetection = detection;
        if (typeof this.onWasteDetected === 'function') {
            this.onWasteDetected(detection);
        }
        return detection;
    }
}

window.VisionModule = VisionModule;
