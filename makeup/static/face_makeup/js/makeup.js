(() => {
    "use strict";

    const TIMEOUT_MS = 60000;
    const MAX_FILE_SIZE = 10 * 1024 * 1024;

    function initialize() {
        const form = document.getElementById("makeup-form");
        if (!form || form.dataset.makeupInitialized === "true") return;
        form.dataset.makeupInitialized = "true";

        const imageInput = document.getElementById("image-input");
        const sourceImage = document.getElementById("source-image");
        const resultImage = document.getElementById("result-image");
        const submitButton = document.getElementById("submit-button");
        const loadingBox = document.getElementById("loading-box");
        const errorBox = document.getElementById("error-box");
        const analysisBox = document.getElementById("analysis-box");

        // ─── بارگذاری میکاپ‌های آماده از Django ───
        const presetsElement = document.getElementById("makeup-presets-data");
        let presets = {};
        try {
            presets = presetsElement
                ? JSON.parse(presetsElement.textContent || "{}")
                : {};
        } catch (e) {
            presets = {};
        }

        // ─── توابع کمکی ───
        function show(element, visible) {
            if (!element) return;
            element.classList.toggle("hidden", !visible);
            element.hidden = !visible;
        }

        function showError(message) {
            if (!errorBox) return;
            errorBox.textContent = message || "";
            show(errorBox, Boolean(message));
        }

        let previousSettings = null;
        function saveSettings() {
            previousSettings = Array.from(form.querySelectorAll('input[name]:not([type="file"]):not([type="hidden"]), select[name]')).map(el => [el.name, el.type === "checkbox" ? el.checked : el.value]);
        }
        document.getElementById("undo-makeup")?.addEventListener("click", () => {
            if (!previousSettings) return;
            const restore = previousSettings;
            saveSettings();
            restore.forEach(([name, value]) => {
                const el = form.elements[name];
                if (!el) return;
                if (el.type === "checkbox") el.checked = value;
                else el.value = value;
            });
            document.querySelectorAll(".preset-button").forEach(el => el.classList.remove("active"));
            if (imageInput.files?.length) form.requestSubmit();
        });

        // ─── اعمال میکاپ آماده ───
        function applyPreset(presetName) {
            const preset = presets[presetName];
            if (!preset) return;

            Object.entries(preset).forEach(([name, value]) => {
                if (name === "name" || name === "description") return;
                const element = form.elements[name];
                if (!element) return;

                if (element.type === "checkbox") {
                    element.checked = Boolean(value);
                } else {
                    element.value = value;
                }
            });
        }

        const initialStyle = new URLSearchParams(window.location.search).get("style");
        if (initialStyle && Object.hasOwn(presets, initialStyle)) {
            applyPreset(initialStyle);
            document.querySelectorAll(".preset-button").forEach(button => {
                button.classList.toggle("active", button.dataset.preset === initialStyle);
            });
        }

        // ─── رویداد دکمه‌های میکاپ آماده ───
        document.querySelectorAll(".preset-button").forEach(btn => {
            btn.addEventListener("click", () => {
                document.querySelectorAll(".preset-button").forEach(b =>
                    b.classList.remove("active")
                );
                btn.classList.add("active");
                saveSettings();
                applyPreset(btn.dataset.preset);
                if (imageInput.files?.length) form.requestSubmit();
            });
        });

        document.getElementById("clear-makeup")?.addEventListener("click", () => {
            saveSettings();
            form.querySelectorAll('input[type="checkbox"]').forEach(el => { el.checked = false; });
            ["lipstick_strength", "blush_opacity"].forEach(name => { form.elements[name].value = 0; });
            document.querySelectorAll(".preset-button").forEach(el => el.classList.remove("active"));
            if (busy) pending = true;
            if (sourceImage && resultImage) resultImage.src = sourceImage.src;
        });

        // ─── پیش‌نمایش عکس آپلود شده ───
        let previewUrl = null;
        imageInput?.addEventListener("change", () => {
            showError("");
            const file = imageInput.files?.[0];
            if (!file) return;

            if (file.size > MAX_FILE_SIZE) {
                imageInput.value = "";
                showError("حجم تصویر نباید بیشتر از ۱۰ مگابایت باشد.");
                return;
            }

            if (resultImage) resultImage.removeAttribute("src");
            show(analysisBox, false);
            if (sourceImage) {
                if (previewUrl) URL.revokeObjectURL(previewUrl);
                previewUrl = URL.createObjectURL(file);
                sourceImage.src = previewUrl;
            }
        });

        // ─── ارسال فرم ───
        let busy = false;
        let pending = false;
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (busy) return;
            busy = true;
            showError("");

            // مخفی کردن نتیجه قبلی و نمایش لودینگ
            if (resultImage) resultImage.src = "";
            show(analysisBox, false);
            show(loadingBox, true);
            if (submitButton) submitButton.disabled = true;

            const formData = new FormData(form);
            formData.set("include_style_examples", "true");

            // ارسال صریح وضعیت تمام چک‌باکس‌ها (چون چک‌باکس خاموش ارسال نمی‌شود)
            form.querySelectorAll('input[type="checkbox"][name]').forEach(cb => {
                formData.set(cb.name, cb.checked ? "true" : "false");
            });

            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), TIMEOUT_MS);

            try {
                const response = await fetch(form.action, {
                    method: "POST",
                    body: formData,
                    signal: controller.signal,
                    headers: { "X-Requested-With": "XMLHttpRequest" }
                });

                const data = await response.json();

                if (!response.ok || !data.success) {
                    throw new Error(data.error || "خطا در پردازش تصویر");
                }

                // نمایش عکس نتیجه
                if (resultImage && data.image_url && !pending) {
                    resultImage.src = data.image_url;
                }

                // نمایش تحلیل چهره
                if (data.analysis && analysisBox && !pending) {
                    analysisBox.replaceChildren();
                    const title = document.createElement("strong");
                    title.textContent = "تحلیل تقریبی چهره";
                    analysisBox.append(title);
                    (data.analysis.paragraphs || []).forEach(text => {
                        const paragraph = document.createElement("p");
                        paragraph.textContent = text;
                        analysisBox.append(paragraph);
                    });
                    if (data.analysis.quality) {
                        const quality = document.createElement("div");
                        quality.className = "analysis-quality";
                        const label = document.createElement("b");
                        label.textContent = "کیفیت تصویر · " + data.analysis.quality.status;
                        quality.append(label);
                        (data.analysis.quality.issues || []).forEach(issue => { const p = document.createElement("p"); p.textContent = issue; quality.append(p); });
                        analysisBox.append(quality);
                    }
                    if (data.analysis.observations?.length) {
                        const heading = document.createElement("h3"); heading.textContent = "اندازه‌های نسبی در این تصویر"; analysisBox.append(heading);
                        const grid = document.createElement("div"); grid.className = "analysis-observations";
                        data.analysis.observations.forEach(item => { const card = document.createElement("div"), title = document.createElement("b"), value = document.createElement("strong"), text = document.createElement("p"); title.textContent=item.title; value.textContent=item.value; text.textContent=item.text; card.append(title,value,text); grid.append(card); });
                        analysisBox.append(grid);
                    }
                    if (data.analysis.plan?.length) {
                        const heading=document.createElement("h3"); heading.textContent="نقشه اجرای میکاپ"; analysisBox.append(heading);
                        const steps=document.createElement("div"); steps.className="analysis-plan";
                        data.analysis.plan.forEach(item=>{ const card=document.createElement("div"), title=document.createElement("b"), text=document.createElement("p"); title.textContent=item.title; text.textContent=item.text; card.append(title,text); steps.append(card); });
                        analysisBox.append(steps);
                    }
                    if (data.analysis.details?.length) {
                        const details = document.createElement("div");
                        details.className = "analysis-details";
                        data.analysis.details.forEach(item => {
                            const card = document.createElement("div");
                            const heading = document.createElement("b");
                            const text = document.createElement("p");
                            heading.textContent = item.title; text.textContent = item.text;
                            card.append(heading, text); details.append(card);
                        });
                        analysisBox.append(details);
                    }
                    if (data.analysis.recommendations?.length) {
                        const choices = document.createElement("div");
                        choices.className = "analysis-choices";
                        data.analysis.recommendations.forEach(item => {
                            const button = document.createElement("button");
                            button.type = "button"; button.className = "secondary";
                            button.textContent = "امتحان سبک " + item.name;
                            button.title = item.reason;
                            button.addEventListener("click", () => {
                                saveSettings(); applyPreset(item.preset);
                                if (imageInput.files?.length) form.requestSubmit();
                            });
                            choices.append(button);
                            const link = document.createElement("a");
                            link.href = (analysisBox.dataset.salonsUrl || "/salons/") + "?style=" + encodeURIComponent(item.preset);
                            link.textContent = "آرایشگاه‌های تهران برای بررسی سبک " + item.name;
                            choices.append(link);
                        });
                        analysisBox.append(choices);
                    }
                    if (data.style_examples?.length) {
                        const section = document.createElement("section");
                        section.className = "style-examples";
                        const heading = document.createElement("h3");
                        heading.textContent = "سه سبک پیشنهادی روی عکس شما";
                        const note = document.createElement("p");
                        note.textContent = "این نمونه‌ها روی تصویر خود شما شبیه‌سازی شده‌اند و عکس افراد دیگر نیستند.";
                        const grid = document.createElement("div");
                        grid.className = "style-example-grid";
                        data.style_examples.forEach(item => {
                            const figure = document.createElement("figure");
                            const image = document.createElement("img");
                            const caption = document.createElement("figcaption");
                            image.src = item.image_url; image.alt = "شبیه‌سازی سبک " + item.name;
                            caption.textContent = item.name + " — " + item.reason;
                            figure.append(image, caption); grid.append(figure);
                        });
                        section.append(heading, note, grid); analysisBox.append(section);
                    }
                    show(analysisBox, true);
                }

            } catch (error) {
                if (error.name === "AbortError") {
                    showError("زمان پردازش به پایان رسید. لطفاً دوباره تلاش کنید.");
                } else {
                    showError(error.message);
                }
            } finally {
                clearTimeout(timeoutId);
                busy = false;
                show(loadingBox, false);
                if (submitButton) submitButton.disabled = false;
                if (pending) { pending = false; form.requestSubmit(); }
            }
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize);
    } else {
        initialize();
    }
})();