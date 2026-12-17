export interface PixelPreviewConfig {
  runtime: string;
  worker: string;
  pyodideUrl?: string;
}

export interface PixelCatalog {
  step_ms: number;
  clips: string[];
  faces: string[];
}

export interface PixelEventCue {
  time_ms: number;
  kind: string;
}

export interface PixelSample {
  rect: [number, number, number, number];
  offset: [number, number];
  ground: number;
  travel_x?: number;
  sprite?: [CanvasImageSource, number, number, number, number];
}

export type PixelMarker = [number, string, string];

export interface PixelFrame {
  size: number;
  time_ms: number;
  duration_ms: number;
  width: number;
  height: number;
  events: PixelEventCue[];
  markers?: PixelMarker[];
  samples: Record<number, PixelSample>;
  _bitmap?: ImageBitmap | null;
}

export interface PixelChoice {
  name: string;
  face: string;
  seed: number;
}

export interface PixelWorkerClient {
  catalog: PixelCatalog;
  getFrame(targetSize: number, choice: PixelChoice, moment: number, signal?: AbortSignal): Promise<PixelFrame>;
  getAngles(targetSize: number): Promise<ImageBitmap>;
  exportFile(path: string, targetSize: number, choice: PixelChoice, direction?: string): Promise<Blob>;
  terminate(): void;
}

export const DIRECTIONS = [
  "front",
  "front_right",
  "right",
  "back_right",
  "back",
  "back_left",
  "left",
  "front_left",
] as const;

export const DIRECTION_LABELS = ["正面", "右前", "右侧", "右后", "背面", "左后", "左侧", "左前"] as const;

export const FACES: Record<string, string> = {
  smile: "微笑",
  happy: "开心",
  laugh: "大笑",
  surprise: "惊讶",
  shy: "害羞",
  puzzled: "疑惑",
  sad: "委屈",
  angry: "生气",
  sleepy: "困倦",
  wink: "单眼眨眼",
  question: "疑问",
  cry: "哭哭",
  love: "心动",
  sparkle: "星星眼",
  dizzy: "晕乎乎",
  think: "知识检索",
  eureka: "魔书灵感",
  glitch: "人偶故障",
  revive: "修复重启",
  proud: "猫嘴小得意",
  flustered: "羞窘冒烟",
  bloom: "花瓣绽放",
  panic: "笨拙慌张",
  hum: "哼歌律动",
  sneeze: "打喷嚏",
  soul_out: "灵魂出窍",
  yawn: "大懒腰哈欠",
  hmph: "傲娇哼一声",
  whistle: "吹口哨目移",
  giggle: "掩嘴偷笑",
  touched: "泪光感动",
  wave: "挥手打招呼",
  clap: "元气鼓掌",
  determined: "燃起干劲",
  eager: "兴奋搓手手",
  munch: "偷吃小点心",
  brainstorm: "头脑风暴演算",
  preen: "整理蝴蝶结",
  stare: "贴屏盯——",
  melt: "融化成水",
  twirl: "原地转圈圈",
  curtsy: "提裙行礼",
  knock_glass: "哈气敲屏幕",
  heart_toss: "魔法飞吻",
  paper_doll: "变薄纸片人",
  puff_cheeks: "鼓腮小河豚",
  loading_doll: "发条加载中",
};

export const CAPTIONS: Record<string, string> = {
  water: "给花浇水",
  mirror_in: "进入魔镜",
  mirror_out: "跃出魔镜",
  swing: "紫藤秋千",
  summon: "魔书传送",
  sip_tea: "茶馆品茶",
  cheer: "花瓣应援",
  reminisce: "记忆沙漏",
  book_portal_in: "魔书传送降临",
  petal_drop_in: "花瓣化形登场",
  clockwork_in: "发条齿轮显现",
  parasol_rain: "洋伞花雨荡入",
  bag_rummage: "翻找菱形小包",
  butterfly_play: "鼻尖停蝴蝶",
  windup_reboot: "发条上弦重启",
  paper_plane: "魔书折纸飞机",
  book_avalanche: "魔书叠叠乐",
  mirror_prank: "魔镜恶作剧",
  fishing_portal: "虚空垂钓",
  snack_summon: "召唤布丁塔",
  magnifier_hunt: "侦探放大镜",
  music_box: "八音盒人偶",
  starlight_lantern: "星愿折纸灯",
  flower_crown: "花环停彩蝶",
  dandelion_wish: "蒲公英许愿",
  ghost_sheet: "白布小幽灵",
  bubble_float_in: "泡泡飘落入场",
  book_portal_out: "跃入魔书退场",
  puddle_melt_out: "水珠消散退场",
  read: "翻书",
  peek: "墙后探头",
  angry: "生气",
  sleepy: "困倦",
  question: "疑问",
  cry: "哭哭",
  love: "心动",
  sparkle: "星星眼",
  dizzy: "晕乎乎",
  think: "知识检索",
  eureka: "魔书灵感",
  glitch: "人偶故障",
  revive: "修复重启",
  proud: "猫嘴小得意",
  flustered: "羞窘冒烟",
  bloom: "花瓣绽放",
  panic: "笨拙慌张",
  hum: "哼歌律动",
  sneeze: "打喷嚏",
  soul_out: "灵魂出窍",
  yawn: "大懒腰哈欠",
  hmph: "傲娇哼一声",
  whistle: "吹口哨目移",
  giggle: "掩嘴偷笑",
  touched: "泪光感动",
  wave: "挥手打招呼",
  clap: "元气鼓掌",
  determined: "燃起干劲",
  eager: "兴奋搓手手",
  munch: "偷吃小点心",
  brainstorm: "头脑风暴演算",
  preen: "整理蝴蝶结",
  stare: "贴屏盯——",
  melt: "融化成水",
  twirl: "原地转圈圈",
  curtsy: "提裙行礼",
  knock_glass: "哈气敲屏幕",
  heart_toss: "魔法飞吻",
  paper_doll: "变薄纸片人",
  puff_cheeks: "鼓腮小河豚",
  loading_doll: "发条加载中",
  walk_jump: "右走接跳",
  breathe_blink: "呼吸与眨眼",
  turn: "八向转身",
  reverse: "起步与反向",
  jump: "正面蹦跳",
  double_jump: "连续蹦跳",
  redirect: "空中改向",
  expressions: "全部表情",
  interrupt: "表情中断",
  walk_right: "向右走",
  walk_left: "向左走",
  back: "转背与回正",
  idle: "呼吸",
  blink: "眨眼",
  smile: "微笑",
  random: "随机动作",
};

export const EVENT_LABELS: Record<string, string> = {
  contact: "脚落地",
  takeoff: "起跳",
  apex: "最高点",
  land: "双脚着地",
  recovered: "站稳",
};

export const ONE_SHOT_CLIPS = new Set([
  "mirror_in",
  "mirror_out",
  "book_portal_in",
  "petal_drop_in",
  "clockwork_in",
  "parasol_rain",
  "bubble_float_in",
  "book_portal_out",
  "puddle_melt_out",
]);

export const TRIO_SIZES = [25, 50, 100] as const;
export const PRESET_SIZES = [25, 32, 50, 100] as const;

export function groundRow(size: number): number {
  return Math.round(size <= 50 ? size - 1 : 49 + (size - 50) * 0.98);
}

export function standingHeight(size: number): number {
  return groundRow(size) + 1 - Math.round((size - 25) / 25);
}

export function summarizeError(error: unknown): string {
  const raw = error instanceof Error && error.message ? error.message.trim() : "";
  if (!raw) return "无法加载画面，请检查网络连接或镜像源配置。";
  const lines = raw
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const summary = lines[lines.length - 1] || raw;
  return summary.length > 160 ? `${summary.slice(0, 157)}…` : summary;
}

export function releaseClipBitmap(clip: PixelFrame | null | undefined): void {
  if (clip && clip._bitmap) {
    clip._bitmap.close();
    clip._bitmap = null;
  }
}

async function bitmapFromRgba(rgba: Uint8Array, width: number, height: number): Promise<ImageBitmap> {
  const clamped = new Uint8ClampedArray(rgba.byteLength);
  clamped.set(rgba);
  return createImageBitmap(new ImageData(clamped, width, height));
}

interface WorkerPendingEntry {
  resolve: (value: unknown) => void;
  reject: (reason?: unknown) => void;
}

export async function createPyodideWorkerClient(
  workerUrl: string,
  runtimeUrl: string,
  pyodideUrl: string,
  onStatus: (stage: string, text: string) => void,
): Promise<PixelWorkerClient> {
  const worker = new Worker(workerUrl, { type: "module" });
  const pending = new Map<number, WorkerPendingEntry>();
  let nextId = 1;
  let terminated = false;

  function failAll(error: Error): void {
    for (const entry of pending.values()) entry.reject(error);
    pending.clear();
  }

  worker.onmessage = (event: MessageEvent) => {
    const message = event.data as {
      type?: string;
      stage?: string;
      text?: string;
      id?: number;
      ok?: boolean;
      result?: unknown;
      error?: string;
    };
    if (message.type === "status") {
      onStatus(message.stage || "", message.text || "");
      return;
    }
    if (message.type === "response" && typeof message.id === "number") {
      const entry = pending.get(message.id);
      if (!entry) return;
      pending.delete(message.id);
      if (message.ok) entry.resolve(message.result);
      else entry.reject(new Error(message.error || "浏览器渲染失败。"));
    }
  };

  worker.onerror = (event: ErrorEvent) => {
    failAll(new Error(event.message || "Pyodide Worker 启动失败。"));
  };

  function call<T>(action: string, payload: Record<string, unknown>, signal?: AbortSignal): Promise<T> {
    if (terminated) {
      return Promise.reject(new Error("Pyodide Worker 已终止。"));
    }
    if (signal?.aborted) {
      return Promise.reject(signal.reason || new DOMException("已取消", "AbortError"));
    }
    const id = nextId++;
    return new Promise<T>((resolve, reject) => {
      let onAbort: (() => void) | null = null;
      if (signal) {
        onAbort = () => {
          if (pending.delete(id)) {
            reject(signal.reason || new DOMException("已取消", "AbortError"));
          }
        };
        signal.addEventListener("abort", onAbort, { once: true });
      }
      pending.set(id, {
        resolve: (value) => {
          if (signal && onAbort) signal.removeEventListener("abort", onAbort);
          resolve(value as T);
        },
        reject: (error) => {
          if (signal && onAbort) signal.removeEventListener("abort", onAbort);
          reject(error);
        },
      });
      worker.postMessage({ id, action, payload });
    });
  }

  let catalog: PixelCatalog;
  try {
    catalog = await call<PixelCatalog>("init", { pyodideUrl, runtimeUrl });
  } catch (error) {
    terminated = true;
    worker.terminate();
    failAll(error instanceof Error ? error : new Error(String(error)));
    throw error;
  }

  return {
    catalog,
    async getFrame(targetSize, choice, moment, signal) {
      const { meta, rgba } = await call<{ meta: PixelFrame; rgba: Uint8Array }>(
        "frame",
        { size: targetSize, clip: choice.name, face: choice.face, seed: choice.seed, time_ms: moment },
        signal,
      );
      const bitmap = await bitmapFromRgba(rgba, meta.width, meta.height);
      if (signal?.aborted) {
        bitmap.close();
        throw signal.reason || new DOMException("已取消", "AbortError");
      }
      for (const sample of Object.values(meta.samples)) {
        sample.sprite = [bitmap, ...sample.rect];
      }
      meta._bitmap = bitmap;
      return meta;
    },
    async getAngles(targetSize) {
      const { width, height, rgba } = await call<{ width: number; height: number; rgba: Uint8Array }>("angles", {
        size: targetSize,
      });
      return bitmapFromRgba(rgba, width, height);
    },
    async exportFile(path, targetSize, choice, direction = "") {
      const { mime, bytes } = await call<{ mime: string; bytes: Uint8Array }>("export", {
        path,
        size: targetSize,
        clip: choice.name,
        face: choice.face,
        seed: choice.seed,
        direction,
      });
      const copy = new Uint8Array(bytes.byteLength);
      copy.set(bytes);
      return new Blob([copy.buffer], { type: mime });
    },
    terminate() {
      if (terminated) return;
      terminated = true;
      worker.terminate();
      failAll(new Error("Pyodide Worker 已终止。"));
    },
  };
}
