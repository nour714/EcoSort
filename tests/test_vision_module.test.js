const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

function loadVisionEnv(mockFetch) {
    const sandbox = {
        fetch: mockFetch,
        window: { ECOSORT_API_URL: '/predict' },
        document: {
            documentElement: { lang: 'ar' },
            createElement: () => ({
                getContext: () => ({ drawImage: () => {} }),
                toBlob: (cb) => cb(new Uint8Array([1, 2, 3])),
            }),
        },
        console,
        FormData: class {
            constructor() { this.entries = []; }
            append(k, v) { this.entries.push([k, v]); }
        },
        Blob: class {
            constructor(parts, opts) {
                this.size = (parts && parts[0] && parts[0].length) || 100;
                this.type = (opts && opts.type) || 'image/jpeg';
            }
        },
        File: class {
            constructor(parts, name, opts) {
                this.size = (parts && parts[0] && parts[0].length) || 100;
                this.name = name;
                this.type = (opts && opts.type) || 'image/jpeg';
            }
        },
    };
    sandbox.window = sandbox;

    const wasteDbCode = fs.readFileSync(path.join(__dirname, '../static/js/data/waste-database.js'), 'utf8');
    vm.runInNewContext(wasteDbCode, sandbox);

    const visionCode = fs.readFileSync(path.join(__dirname, '../static/js/modules/vision-module.js'), 'utf8');
    vm.runInNewContext(visionCode, sandbox);

    return sandbox;
}

test('VisionModule: TrashNet plastic maps to generic_plastic (no fake PET) and trash maps to trash bin', () => {
    const { VisionModule } = loadVisionEnv();
    const vmInst = new VisionModule();

    const genericPlastic = vmInst.mapBackendClassToWasteItem('plastic', 'Plastic');
    assert.equal(genericPlastic.id, 'generic_plastic');
    assert.equal(genericPlastic.resinCode, null);

    const petBottle = vmInst.mapBackendClassToWasteItem('plastic', 'PET');
    assert.equal(petBottle.id, 'pet_bottle');

    const trashItem = vmInst.mapBackendClassToWasteItem('trash');
    assert.equal(trashItem.binType, 'trash');
    assert.notEqual(trashItem.binType, 'organic');
});

test('VisionModule: preserves null inferenceTimeMs (no fabricated latency) and downscales > 3 MB files', async () => {
    let uploadedSize = 0;
    const mockFetch = async (_url, opts) => {
        uploadedSize = opts.body.entries[0][1].size;
        return {
            ok: true,
            status: 200,
            json: async () => ({
                status: 'success',
                class_name: 'paper',
                material: 'Paper',
                confidence: 94.0,
                decision: 'confident',
                inference_time_ms: null,
                top_k: [],
            }),
        };
    };

    const { VisionModule, Blob } = loadVisionEnv(mockFetch);
    const vmInst = new VisionModule();
    let downscaleCalled = false;
    vmInst.downscaleImage = async () => {
        downscaleCalled = true;
        return new Blob([new Uint8Array(400 * 1024)]);
    };

    const bigFile = new Blob([new Uint8Array(4 * 1024 * 1024)], { type: 'image/jpeg' });
    const res = await vmInst.classifyWithBackend(bigFile);

    assert.ok(downscaleCalled);
    assert.equal(uploadedSize, 400 * 1024);
    assert.equal(res.inferenceTimeMs, null);
    assert.equal(res.item.id, 'paper_sheet');
});

test('VisionModule: handles HTTP 413 and 503 cleanly without leaking dev commands', async () => {
    const { VisionModule, Blob } = loadVisionEnv(async () => ({
        ok: false,
        status: 413,
        json: async () => { throw new SyntaxError('HTML error page'); },
    }));
    const vmInst = new VisionModule();
    const sample = new Blob([new Uint8Array(512)], { type: 'image/jpeg' });

    await assert.rejects(
        () => vmInst.classifyWithBackend(sample),
        (err) => /4 ميجابايت/.test(err.message) && !err.message.includes('python app.py')
    );

    const env503 = loadVisionEnv(async () => ({
        ok: false,
        status: 503,
        json: async () => ({ status: 'error', code: 'MODEL_NOT_LOADED', message: 'ملف أوزان VGG16 غير محمّل' }),
    }));
    const vm503 = new env503.VisionModule();
    await assert.rejects(
        () => vm503.classifyWithBackend(new env503.Blob([new Uint8Array(512)])),
        (err) => err.message.includes('VGG16')
    );
});
