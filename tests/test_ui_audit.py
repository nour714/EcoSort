# -*- coding: utf-8 -*-
import os
import sys
import threading
import pytest
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import app

VIEWPORTS = [
    {"name": "iPhone SE", "width": 320, "height": 568},
    {"name": "Android baseline", "width": 360, "height": 740},
    {"name": "iPhone 12/13/14", "width": 390, "height": 844},
    {"name": "iPad Mini Portrait", "width": 768, "height": 1024},
    {"name": "iPad Landscape", "width": 1024, "height": 768},
    {"name": "Desktop baseline", "width": 1440, "height": 900},
]


@pytest.fixture(scope="session")
def live_server():
    server = make_server("127.0.0.1", 0, app)
    port = server.port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"
    yield url
    server.shutdown()


@pytest.fixture(scope="module")
def browser_instance():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


def test_viewports_no_horizontal_overflow_and_no_page_errors(live_server, browser_instance):
    for vp in VIEWPORTS:
        context = browser_instance.new_context(viewport={"width": vp["width"], "height": vp["height"]})
        page = context.new_page()
        page_errors = []
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        page.goto(live_server, wait_until="networkidle")
        page.wait_for_selector("#wizard-step-1")
        assert len(page_errors) == 0, f"Page errors in AR mode at {vp['name']}: {page_errors}"

        overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, f"Horizontal overflow in AR at {vp['name']}"

        page.click("#lang-toggle-btn")
        page.wait_for_timeout(200)
        assert len(page_errors) == 0, f"Page errors in EN mode at {vp['name']}: {page_errors}"

        overflow_en = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow_en, f"Horizontal overflow in EN at {vp['name']}"

        context.close()


def test_step_navigation_scan_and_cvdl_benchmarks(live_server, browser_instance):
    """Verifies scan controls, hidden CV/DL lab disclosure, /api/benchmarks payload, and Step 1 <-> 2 navigation."""
    context = browser_instance.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.goto(live_server, wait_until="networkidle")

    assert page.is_visible("#wizard-step-1")
    assert page.is_visible("#btn-trigger-camera")
    assert page.is_visible("#btn-trigger-upload")
    assert page.is_visible("#cv-dropzone")
    assert page.locator("#manual-waste-selector").count() == 0
    assert not page.is_visible("#cv-tech-details-disclosure")

    # Verify /api/benchmarks backend endpoint still serves VGG16 (89.04%) & CV 377 benchmarks
    bench_resp = page.request.get(f"{live_server}/api/benchmarks")
    assert bench_resp.status == 200
    bench_text = bench_resp.text()
    assert "VGG16" in bench_text
    assert "89.04" in bench_text
    assert "Combined CV" in bench_text

    # Transition to Step 2 and back
    page.evaluate("() => window.app.goToStep(2)")
    page.wait_for_timeout(250)
    assert page.is_visible("#wizard-step-2")
    page.evaluate("() => window.app.goToStep(1)")
    page.wait_for_timeout(250)
    assert page.is_visible("#wizard-step-1")

    context.close()


def test_decision_gating_confident_uncertain_rejected(live_server, browser_instance):
    context = browser_instance.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.goto(live_server, wait_until="networkidle")

    # 1. Confident classification -> result card visible & Next enabled
    page.evaluate("""() => {
        window.app.handleWasteDetected({
            decision: 'confident',
            confidence: 92.4,
            isPreset: false,
            item: window.WASTE_DATABASE.find(w => w.id === 'pet_bottle'),
            qualityWarnings: [],
            topK: [{ materialId: 'pet_bottle', materialNameAr: 'بلاستيك', materialNameEn: 'Plastic', confidence: 92.4 }]
        });
    }""")
    page.wait_for_timeout(200)
    assert page.is_visible("#card-inspection-result")
    assert page.is_enabled("#btn-go-to-route")

    # 2. Rejected -> details hidden, Next disabled
    page.evaluate("""() => {
        window.app.handleWasteDetected({
            decision: 'rejected',
            confidence: 32.0,
            isPreset: false,
            item: window.WASTE_DATABASE.find(w => w.id === 'mixed_trash'),
            qualityWarnings: ['image_blurry'],
            topK: []
        });
    }""")
    page.wait_for_timeout(150)
    assert "decision-banner-rejected" in page.get_attribute("#cv-decision-banner", "class")
    assert not page.is_visible(".detection-top-row")
    assert not page.is_enabled("#btn-go-to-route")

    # 3. Uncertain -> candidate chips shown, clicking chip confirms & enables Next
    page.evaluate("""() => {
        window.app.handleWasteDetected({
            decision: 'uncertain',
            confidence: 58.0,
            isPreset: false,
            item: window.WASTE_DATABASE.find(w => w.id === 'generic_plastic'),
            qualityWarnings: [],
            topK: [
                { materialId: 'generic_plastic', materialNameAr: 'بلاستيك', materialNameEn: 'Plastic', confidence: 58 },
                { materialId: 'glass_bottle', materialNameAr: 'زجاج', materialNameEn: 'Glass', confidence: 30 }
            ]
        });
    }""")
    page.wait_for_timeout(150)
    assert not page.is_enabled("#btn-go-to-route")
    chips = page.query_selector_all(".candidate-chip-btn")
    assert len(chips) == 2
    chips[0].click()
    page.wait_for_timeout(150)
    assert page.is_enabled("#btn-go-to-route")

    context.close()


def test_location_picker_and_route_summary(live_server, browser_instance):
    context = browser_instance.new_context(viewport={"width": 1024, "height": 768})
    page = context.new_page()
    page.goto(live_server, wait_until="networkidle")

    page.evaluate("""() => {
        window.app.handleWasteDetected({
            decision: 'confident',
            confidence: 92.4,
            isPreset: false,
            item: window.WASTE_DATABASE.find(w => w.id === 'pet_bottle'),
            qualityWarnings: [],
            topK: []
        });
    }""")
    page.wait_for_timeout(150)
    page.click("#btn-go-to-route")
    page.wait_for_timeout(250)
    assert page.is_visible("#wizard-step-2")

    page.fill("#location-search-input", "ai")
    page.wait_for_timeout(150)
    page.click('.location-card[data-node-id="ai"]')
    page.wait_for_timeout(150)
    assert page.evaluate("() => localStorage.getItem('ecosort_user_location')") == "ai"

    page.click("#btn-go-to-step-3")
    page.wait_for_timeout(300)
    assert page.is_visible("#wizard-step-3")
    assert page.is_visible("#card-route-summary")
    assert len(page.query_selector_all("#metric-walking-steps-list .walking-step-item")) >= 1

    page.click("#advanced-route-disclosure summary")
    page.wait_for_timeout(200)
    assert page.is_visible("#btn-algo-dijkstra")
    assert page.is_visible("#btn-algo-astar")

    context.close()


def test_modal_accessibility_focus_trap_and_escape(live_server, browser_instance):
    context = browser_instance.new_context(viewport={"width": 1024, "height": 768})
    page = context.new_page()
    page.goto(live_server, wait_until="networkidle")

    page.evaluate("() => window.app.openNodeModal(window.app.graph.getNode('ai'))")
    page.wait_for_timeout(200)
    assert page.is_visible("#node-details-modal")
    assert page.evaluate("() => document.activeElement ? document.activeElement.id : null") == "btn-close-node-modal"

    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    assert not page.is_visible("#node-details-modal")

    context.close()


def test_accessibility_axe_audit(live_server, browser_instance):
    context = browser_instance.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.goto(live_server, wait_until="networkidle")

    axe_path = os.path.join(os.path.dirname(__file__), "axe.min.js")
    if os.path.exists(axe_path):
        with open(axe_path, "r", encoding="utf-8") as f:
            axe_script = f.read()
        page.evaluate(axe_script)

        results = page.evaluate("""async () => {
            const res = await axe.run(document, {
                runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa'] }
            });
            return res.violations
                .filter(v => v.impact === 'critical' || v.impact === 'serious')
                .map(v => ({ id: v.id, impact: v.impact, help: v.help }));
        }""")
        assert len(results) == 0, f"Axe accessibility violations found: {results}"

    context.close()
