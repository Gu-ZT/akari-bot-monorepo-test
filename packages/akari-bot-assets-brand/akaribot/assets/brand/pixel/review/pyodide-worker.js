const DEFAULT_PYODIDE_URLS = [
  'https://cdn.jsdelivr.net/pyodide/v0.29.5/full/',
  'https://fastly.jsdelivr.net/pyodide/v0.29.5/full/',
  'https://gcore.jsdelivr.net/pyodide/v0.29.5/full/',
];

const BOOTSTRAP_PYTHON = `
import io
import json
import sys
import zipfile

def _akari_unpack(raw_bytes):
    with zipfile.ZipFile(io.BytesIO(bytes(raw_bytes))) as archive:
        archive.extractall('/akari_pixel')
    if '/akari_pixel' not in sys.path:
        sys.path.insert(0, '/akari_pixel')
`;

const BRIDGE_PYTHON = `
import json
from PIL import Image
import preview

if not hasattr(Image.Image, 'get_flattened_data'):
    Image.Image.get_flattened_data = Image.Image.getdata

_akari_last_bytes = b''

def _akari_catalog():
    _, data = preview.render_request('/api/catalog', {})
    return data.decode('utf-8')

def _akari_frame(size, clip, face, seed, time_ms):
    global _akari_last_bytes
    meta_json, _, _, raw = preview.render_frame_raw(
        {
            'size': str(size),
            'clip': clip,
            'face': face,
            'seed': str(seed),
            'time_ms': str(time_ms),
        }
    )
    _akari_last_bytes = raw
    return meta_json

def _akari_angles(size, direction=''):
    global _akari_last_bytes
    params = {'size': str(size)}
    if direction:
        params['direction'] = direction
    width, height, raw = preview.render_angles_raw(params)
    _akari_last_bytes = raw
    return json.dumps({'width': width, 'height': height}, separators=(',', ':'))

def _akari_export(path, size, clip, face, seed, direction=''):
    global _akari_last_bytes
    params = {'size': str(size), 'clip': clip, 'face': face, 'seed': str(seed)}
    if direction:
        params['direction'] = direction
    mime, data = preview.render_request(path, params)
    _akari_last_bytes = data
    return mime

def _akari_take_bytes():
    global _akari_last_bytes
    data = _akari_last_bytes
    _akari_last_bytes = b''
    return data
`;

let bridge = null;
let initPromise = null;

function postStatus(stage, text) {
  self.postMessage({ type: 'status', stage, text });
}

function normalizeBaseUrl(rawUrl) {
  const trimmed = String(rawUrl || '').trim();
  if (!trimmed) return '';
  const resolved = new URL(trimmed, self.location.href).href;
  return resolved.endsWith('/') ? resolved : `${resolved}/`;
}

function buildCandidates(customUrl) {
  const list = [];
  const custom = normalizeBaseUrl(customUrl);
  if (custom) list.push(custom);
  for (const url of DEFAULT_PYODIDE_URLS) {
    if (!list.includes(url)) list.push(url);
  }
  return list;
}

async function fetchRuntimeZip(runtimeUrl) {
  const target = new URL(runtimeUrl || './pixel_runtime.zip', self.location.href);
  const response = await fetch(target);
  if (!response.ok) {
    throw new Error(`无法加载像素引擎包 ${target.pathname}（HTTP ${response.status}）`);
  }
  return new Uint8Array(await response.arrayBuffer());
}

async function loadPyodideWithFallback(customUrl) {
  const candidates = buildCandidates(customUrl);
  let lastError = null;
  for (let index = 0; index < candidates.length; index++) {
    const indexURL = candidates[index];
    const moduleUrl = new URL('pyodide.mjs', indexURL).href;
    if (index > 0) {
      postStatus('runtime', `正在切换 Pyodide 镜像源（${index + 1}/${candidates.length}）…`);
    }
    try {
      const module = await import(moduleUrl);
      const pyodide = await module.loadPyodide({ indexURL });
      return pyodide;
    } catch (error) {
      lastError = error;
    }
  }
  throw new Error('所有 Pyodide 镜像源均加载失败，请检查网络或配置自托管镜像地址。', {
    cause: lastError,
  });
}

function takeTransferredBytes() {
  const pyBytes = bridge.takeBytes();
  const bufferView = pyBytes.getBuffer('u8');
  try {
    // 从 WASM 线性内存复制为独立缓冲区，确保可安全零拷贝转移且不分离 WASM 堆。
    return bufferView.data.slice();
  } finally {
    bufferView.release();
    pyBytes.destroy();
  }
}

async function initialize({ pyodideUrl, runtimeUrl }) {
  if (bridge) return;
  if (initPromise) return initPromise;
  initPromise = (async () => {
    postStatus('runtime', '正在加载 Python 运行时（首次约 10 MB，随后由浏览器缓存）…');
    const zipPromise = fetchRuntimeZip(runtimeUrl);
    const pyodide = await loadPyodideWithFallback(pyodideUrl);

    postStatus('pillow', '正在加载 Pillow 图像库…');
    await pyodide.loadPackage('pillow');

    postStatus('bundle', '正在解包小可像素引擎…');
    const zipBytes = await zipPromise;
    pyodide.runPython(BOOTSTRAP_PYTHON);
    const unpack = pyodide.globals.get('_akari_unpack');
    try {
      unpack(zipBytes);
    } finally {
      unpack.destroy();
    }

    postStatus('ready', '正在初始化小可角色数据…');
    pyodide.runPython(BRIDGE_PYTHON);
    bridge = {
      catalog: pyodide.globals.get('_akari_catalog'),
      frame: pyodide.globals.get('_akari_frame'),
      angles: pyodide.globals.get('_akari_angles'),
      exportFile: pyodide.globals.get('_akari_export'),
      takeBytes: pyodide.globals.get('_akari_take_bytes'),
    };
  })().catch(error => {
    initPromise = null;
    throw error;
  });
  return initPromise;
}

self.onmessage = async event => {
  const { id, action, payload } = event.data;
  try {
    if (action === 'init') {
      await initialize(payload || {});
      const catalog = JSON.parse(bridge.catalog());
      self.postMessage({ type: 'response', id, ok: true, result: catalog });
      return;
    }
    if (!bridge) {
      throw new Error('Pyodide 运行时尚未完成初始化。');
    }
    if (action === 'frame') {
      const meta = JSON.parse(
        bridge.frame(payload.size, payload.clip, payload.face, payload.seed, payload.time_ms),
      );
      const rgba = takeTransferredBytes();
      self.postMessage(
        { type: 'response', id, ok: true, result: { meta, rgba } },
        [rgba.buffer],
      );
      return;
    }
    if (action === 'angles') {
      const info = JSON.parse(bridge.angles(payload.size, payload.direction || ''));
      const rgba = takeTransferredBytes();
      self.postMessage(
        { type: 'response', id, ok: true, result: { ...info, rgba } },
        [rgba.buffer],
      );
      return;
    }
    if (action === 'export') {
      const mime = bridge.exportFile(
        payload.path,
        payload.size,
        payload.clip,
        payload.face,
        payload.seed,
        payload.direction || '',
      );
      const bytes = takeTransferredBytes();
      self.postMessage(
        { type: 'response', id, ok: true, result: { mime, bytes } },
        [bytes.buffer],
      );
      return;
    }
    throw new Error(`未知指令：${action}`);
  } catch (error) {
    self.postMessage({
      type: 'response',
      id,
      ok: false,
      error: error instanceof Error ? error.message : String(error),
    });
  }
};
