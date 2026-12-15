const byId = id => document.getElementById(id);
const offline = location.protocol === 'file:';
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const directions = ['front', 'front_right', 'right', 'back_right', 'back', 'back_left', 'left', 'front_left'];
const labels = ['正面', '右前', '右侧', '右后', '背面', '左后', '左侧', '左前'];
const faces = {
  smile:'微笑', happy:'开心', laugh:'大笑', surprise:'惊讶', shy:'害羞', puzzled:'疑惑', sad:'委屈',
  angry:'生气', sleepy:'困倦', wink:'单眼眨眼', question:'疑问', cry:'哭哭', love:'心动', sparkle:'星星眼', dizzy:'晕乎乎'
};
const captions = {
  water:'给花浇水', mirror_in:'进入魔镜', mirror_out:'跃出魔镜', swing:'紫藤秋千',
  read:'翻书', peek:'墙后探头', question:'疑问', cry:'哭哭', love:'心动', sparkle:'星星眼', dizzy:'晕乎乎',
  walk_jump:'右走接跳', breathe_blink:'呼吸与眨眼', turn:'八向转身', reverse:'起步与反向', jump:'正面蹦跳',
  double_jump:'连续蹦跳', redirect:'空中改向', expressions:'全部表情', interrupt:'表情中断', walk_right:'向右走',
  walk_left:'向左走', back:'转背与回正', idle:'呼吸', blink:'眨眼', smile:'微笑', random:'随机动作'
};
const events = {contact:'脚落地', takeoff:'起跳', apex:'最高点', land:'双脚着地', recovered:'站稳'};
const presets = [25, 32, 50, 100];
const oneShot = new Set(['mirror_in', 'mirror_out']);
const trio = [25, 50, 100];
const strips = new Map();
const offlineAtlases = new Map();
const clipSelect = byId('clip');
const faceSelect = byId('face');
const slider = byId('range');
const resolution = byId('resolution');
let motion = true, playing = !reduceMotion.matches, ready = false;
let size = 50, angle = 0, time = 0, last = 0, step = 40, seed = 7;
let catalog, offlineSizes, active, stripTimer, currentMarker = -1;

async function imageAt(source) {
  const image = new Image();
  image.src = source;
  await image.decode();
  return image;
}

async function jsonAt(url, signal) {
  const response = await fetch(url, {signal});
  if (!response.ok) throw new Error(`${url} (${response.status})`);
  return response.json();
}

async function loadStrip(number) {
  if (strips.has(number)) return;
  const image = offline ? offlineSizes : await imageAt(`/api/angles.png?size=${number}`);
  strips.set(number, image);
}

function still(number, index) {
  const top = offline ? (number - 25) * (24 + number) / 2 : 0;
  const sprite = [strips.get(number), (offline ? 100 : number) * index, top, number, number];
  return {sprite, offset:[0,0], ground:groundRow(number)};
}

function params(number, choice) {
  return new URLSearchParams({size:number, clip:choice.name, face:choice.face, seed:choice.seed});
}

async function offlineClip(number, name) {
  const library = libraries[number], clip = library.clips[name];
  if (!offlineAtlases.has(number)) offlineAtlases.set(number, await imageAt(`${number}/atlas.png`));
  const atlas = offlineAtlases.get(number);
  const samples = [];
  for (const frame of clip.frames) {
    const sample = {sprite:[atlas, ...library.rectangles[frame.image]], offset:frame.offset, ground:frame.pivot2[1] / 2,
      travel_x:name === 'swing' ? 0 : frame.offset[0]};
    for (let elapsed = 0; elapsed < frame.duration_ms; elapsed += step) samples.push(sample);
  }
  return {...clip, samples, markers:[], events:clip.frames.flatMap(frame => frame.events)};
}

function frameTime() {
  return Math.floor(time / step) * step;
}

async function liveFrame(state) {
  const query = params(size, state.choice);
  query.set('time_ms', frameTime());
  const data = await jsonAt(`/api/frame?${query}`, state.controller.signal);
  const atlas = await imageAt(data.atlas);
  for (const sample of Object.values(data.samples)) sample.sprite = [atlas, ...sample.rect];
  return data;
}

async function requestFrame(state) {
  if (state.pending) return;
  state.pending = true;
  const revision = state.revision;
  try {
    const frame = await liveFrame(state);
    if (state !== active) return;
    state.pending = false;
    if (revision === state.revision && frame.size === size && (playing || frame.time_ms === frameTime())) {
      state.clip = frame;
      display(frame.time_ms);
    }
    if (frame.size !== size || frame.time_ms !== frameTime() || revision !== state.revision) paint();
  } catch (error) {
    if (state === active) showError(error);
  }
}

function selection() {
  return {name:clipSelect.value, face:faceSelect.value, seed};
}

function setPlaying(value) {
  playing = value;
  last = 0;
  byId('play').setAttribute('aria-label', value ? '暂停' : '播放');
  byId('play').querySelector('use').setAttribute('href', value ? '#pause' : '#start');
}

function updateOptions() {
  const random = clipSelect.value === 'random';
  const specified = random || clipSelect.value in faces || ['expressions','interrupt'].includes(clipSelect.value);
  faceSelect.disabled = specified || offline;
  if (faceSelect.disabled) faceSelect.value = 'auto';
  byId('sequence').hidden = !motion || !random;
  byId('motionTools').hidden = !motion;
  byId('animate').setAttribute('aria-pressed', motion);
  byId('static').setAttribute('aria-pressed', !motion);
  byId('play').hidden = byId('speed').hidden = !motion;
  byId('step').hidden = motion;
  byId('pixels').value = size;
  byId('pixels').disabled = motion && offline;
  resolution.value = size;
  resolution.setAttribute('aria-valuetext', `${size} × ${size} px`);
  byId('resolutionControl').hidden = motion && offline;
  byId('seed').value = seed;
  for (const button of byId('sizes').children) button.setAttribute('aria-pressed', Number(button.textContent) === size);
  byId('random').setAttribute('aria-pressed', random);
  if (!ready || !random || !motion) byId('title').textContent = motion ? captions[clipSelect.value] : labels[angle];
  byId('download').querySelector('span').textContent = motion ? '导出动画' : '导出图片';
  const href = motion ? `/api/animation.apng?${params(size, selection())}` : `/api/angles.png?size=${size}&direction=${directions[angle]}`;
  const link = byId('download');
  link.href = offline ? (motion ? `${size}/${clipSelect.value}.apng` : `front/${size}.png`) : href;
  link.download = `akari_${motion ? clipSelect.value : directions[angle]}_${size}${random && motion ? '_' + seed : ''}.${motion ? 'apng' : 'png'}`;
  if (offline && !motion) link.querySelector('span').textContent = '导出正面图';
}

function showMarkers(markers) {
  currentMarker = -1;
  byId('markers').replaceChildren(...markers.map(([moment, name, face], index) => {
    const button = document.createElement('button');
    const order = document.createElement('small');
    order.textContent = String(index + 1).padStart(2,'0');
    button.append(order, `${captions[name]} · ${faces[face]}`);
    button.onclick = () => seek(moment);
    return button;
  }));
}

function groundRow(number) {
  return Math.round(number <= 50 ? number - 1 : 49 + (number - 50) * 0.98);
}

function standingHeight(number) {
  return groundRow(number) + 1 - Math.round((number - 25) / 25);
}

function drawStrip() {
  byId('stripSize').textContent = `${size} × ${size} px`;
  Array.from(byId('angles').children).forEach((button, index) => {
    draw(button.firstChild, still(size, index), 95, 100, 100, 98, 0, false);
    button.setAttribute('aria-pressed', !motion && index === angle);
  });
}

function updateStrip() {
  clearTimeout(stripTimer);
  if (strips.has(size)) return drawStrip();
  const number = size;
  stripTimer = setTimeout(async () => {
    try {
      await loadStrip(number);
      if (size === number) drawStrip();
    } catch (error) {
      if (size === number) showError(error);
    }
  }, 80);
}

async function refresh() {
  ready = false;
  active?.controller.abort();
  clearTimeout(stripTimer);
  updateOptions();
  const state = {choice:selection(), controller:new AbortController(), clips:{}, revision:0};
  active = state;
  byId('loading').hidden = byId('error').hidden = true;
  byId('stage').setAttribute('aria-busy', true);
  byId('note').textContent = '正在生成…';
  byId('counter').textContent = '';
  byId('markers').replaceChildren();
  byId('progress').textContent = '';
  const delay = setTimeout(() => {if (active === state) byId('loading').hidden = false}, 160);
  try {
    if (motion && !offline) {
      state.clip = await liveFrame(state);
    } else {
      await Promise.all([...new Set([size, ...trio])].map(async number => {
        await loadStrip(number);
        if (motion && offline) state.clips[number] = await offlineClip(number, state.choice.name);
      }));
      state.clip = state.clips[size];
    }
    if (active !== state) return;
    const clip = state.clip;
    slider.min = motion ? 0 : 25;
    slider.max = motion ? clip.duration_ms - step : 100;
    slider.step = motion ? step : 1;
    if (motion) time %= clip.duration_ms;
    showMarkers(clip?.markers || []);
    updateStrip();
    ready = true;
    last = 0;
    paint();
  } catch (error) {
    if (active === state) showError(error);
  } finally {
    clearTimeout(delay);
    if (active === state) {
      byId('loading').hidden = true;
      byId('stage').setAttribute('aria-busy', false);
    }
  }
}

function showError(error) {
  ready = false;
  console.error(error);
  byId('error').hidden = false;
  byId('loading').hidden = true;
  byId('note').textContent = offline ? '请检查本地预览资源。' : '请确认 Python 预览服务正在运行。';
}

function sample(number) {
  if (!motion) return still(number, angle);
  if (offline) return active.clips[number].samples[Math.floor(time / step)];
  return active.clip.samples[number];
}

function draw(canvas, frame, bodyHeight, width, height, baseline, margin, guide = true) {
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  const context = canvas.getContext('2d');
  context.imageSmoothingEnabled = false;
  context.clearRect(0, 0, width, height);
  const scale = bodyHeight / standingHeight(size);
  const edge = Math.round(size * scale);
  const aboveGround = Math.round((frame.ground + 1) * scale);
  const travel = frame.travel_x ?? 0;
  const space = Math.max(0, (width - edge) / 2 - margin);
  const start = Math.round((width - edge) / 2 + Math.max(-space, Math.min(space, travel * scale)) + (frame.offset[0] - travel) * scale);
  const top = baseline - aboveGround + Math.round(frame.offset[1] * scale);
  const [image, sourceX, sourceY] = frame.sprite;
  context.drawImage(image, sourceX, sourceY, size, frame.ground + 1, start, top, edge, aboveGround);
  if (guide && byId('ground').checked) {
    context.fillStyle = '#cb87bc';
    context.fillRect(0, baseline, width, 1);
  }
}

function paint() {
  if (!ready) return;
  const moment = frameTime();
  if (motion && !offline && (active.clip.time_ms !== moment || active.clip.size !== size)) {
    requestFrame(active);
    return;
  }
  display(moment);
}

function display(moment) {
  const frame = sample(size), clip = active.clip;
  const stage = byId('stage');
  const fixed = Number(byId('zoom').value);
  const nativeHeight = standingHeight(size);
  const target = fixed ? nativeHeight * fixed : Math.floor(Math.min((stage.clientWidth - 24) * .7, (stage.clientHeight - 22) / 1.2));
  const edge = Math.round(size * target / nativeHeight);
  const margin = motion && ['random', 'swing'].includes(active.choice.name) ? Math.round(size * .1) : 0;
  const room = Math.ceil(margin * target / nativeHeight);
  const width = Math.max(stage.clientWidth - 24, edge + 2 * room);
  const height = Math.max(stage.clientHeight - 22, Math.ceil(edge * 1.12) + 2);
  const baseline = Math.round((height + (fixed ? edge : target) * 1.12) / 2) - 1;
  draw(byId('hero'), frame, target, width, height, baseline, room);
  const jump = Math.round(size * .12);
  for (const id of ['actual','inverse']) draw(byId(id), frame, nativeHeight, size + 2 * margin, size + jump + 2, frame.ground + 1 + jump, margin);
  const context = byId('trio').getContext('2d');
  context.clearRect(0, 0, 266, 128);
  trio.forEach((number, index) => {
    const other = sample(number);
    const across = other.offset[0] - (other.travel_x ?? 0);
    context.drawImage(...other.sprite, [12, 62, 146][index] + across, 115 - other.ground + other.offset[1], number, number);
  });
  byId('actualSize').textContent = `${size} × ${size} px`;
  byId('info').textContent = `${size} × ${size} px  /  ${Number((edge / size).toFixed(2))}×`;
  slider.value = motion ? moment : size;
  byId('clock').textContent = motion ? `${moment} / ${clip.duration_ms} ms` : `${size} × ${size} px`;
  if (!motion) {
    byId('note').textContent = `${labels[angle]} · ${size % 2 ? '单列中线' : '双列之间'}`;
    byId('counter').textContent = `中线 ${(size - 1) / 2} px`;
    return;
  }
  const cues = clip.events.filter(event => event.time_ms <= moment && event.time_ms > moment - 180).map(event => events[event.kind]);
  const choice = active.choice;
  let name = captions[choice.name], face = faces[choice.face];
  if (choice.name === 'expressions') face = faces[catalog.faces[Math.floor(moment / 1200)]];
  if (choice.name === 'random') {
    const index = clip.markers.findLastIndex(([start]) => start <= moment);
    const [, action, expression] = clip.markers[index];
    name = captions[action];
    face = faces[expression];
    byId('title').textContent = name;
    if (currentMarker !== index) {
      currentMarker = index;
      const count = catalog.faces.length;
      byId('progress').textContent = `第 ${seed % count + 1} / ${count} 组 · 第 ${index + 1} / ${clip.markers.length} 段`;
      Array.from(byId('markers').children).forEach((button, position) => button.setAttribute('aria-pressed', position === index));
    }
  }
  byId('note').textContent = [name, face, ...cues].filter(Boolean).join(' · ');
  const source = offline ? `${clip.frames.length} 个关键帧` : '实时渲染';
  byId('counter').textContent = `${source} · ${1000 / step} fps`;
}

function changeSize(number) {
  if (!Number.isInteger(number) || number < 25 || number > 100) {
    byId('pixels').value = size;
    return;
  }
  if (size === number) return;
  size = number;
  if (!motion || offline || !ready) return refresh();
  updateOptions();
  updateStrip();
  paint();
}

function mode(value) {
  motion = value;
  time = 0;
  if (motion && offline && !presets.includes(size)) size = presets.reduce((best, next) => Math.abs(next-size) < Math.abs(best-size) ? next : best);
  setPlaying(motion && !reduceMotion.matches);
  refresh();
}

function seek(moment) {
  if (!ready) return;
  time = moment;
  last = 0;
  active.revision++;
  paint();
}

function advance(delta) {
  if (!ready) return;
  setPlaying(false);
  if (!motion) return changeSize(size + delta * Number(byId('step').value));
  const duration = active.clip.duration_ms;
  const target = frameTime() + step * delta;
  seek(oneShot.has(active.choice.name) ? Math.max(0, Math.min(target, duration - step)) : (target + duration) % duration);
}

function togglePlayback() {
  if (!playing && ready && motion && oneShot.has(active.choice.name) && frameTime() === active.clip.duration_ms - step) {
    seek(0);
  }
  setPlaying(!playing);
}

function rollSeed() {
  const count = catalog.faces.length;
  return Math.floor(Math.random() * Math.floor(2 ** 32 / count)) * count;
}

function nextSeed() {
  return (seed + 1) % catalog.faces.length && seed < 4294967295 ? seed + 1 : rollSeed();
}

function nextGroup() {
  shuffle(nextSeed());
}

function shuffle(value) {
  clipSelect.value = 'random';
  faceSelect.value = 'auto';
  seed = value;
  time = 0;
  setPlaying(true);
  refresh();
}

function tick(now) {
  if (ready && motion && playing && last) {
    const before = Math.floor(time / step);
    const duration = active.clip.duration_ms;
    time += (now - last) * Number(byId('speed').value);
    if (time >= duration && oneShot.has(active.choice.name)) {
      setPlaying(false);
      seek(duration - step);
    } else if (time >= duration && clipSelect.value === 'random' && byId('autoNext').checked) {
      nextGroup();
    } else {
      time %= duration;
      if (Math.floor(time / step) !== before) paint();
    }
  }
  last = now;
  requestAnimationFrame(tick);
}

async function setup() {
  if (offline) {
    await new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'data.js';
      script.onload = resolve;
      script.onerror = reject;
      document.head.append(script);
    });
    offlineSizes = await imageAt('sizes.png');
    catalog = {clips:Object.keys(libraries[50].clips), faces:Object.keys(faces), step_ms:40};
  } else {
    catalog = await jsonAt('/api/catalog');
  }
  step = catalog.step_ms;
  byId('connection').textContent = offline ? '离线预览' : 'Python 已连接';
  byId('connection').classList.toggle('live', !offline);
  byId('offline').hidden = !offline;
  byId('random').hidden = byId('faceLabel').hidden = offline;
  for (const [value, label] of Object.entries(captions)) {
    if (catalog.clips.includes(value)) clipSelect.add(new Option(label, value));
  }
  for (const name of catalog.faces) faceSelect.add(new Option(faces[name], name));
  labels.forEach((label, index) => {
    const button = document.createElement('button'), canvas = document.createElement('canvas');
    canvas.width = canvas.height = 100;
    button.append(canvas, label);
    button.onclick = () => {angle = index; mode(false)};
    byId('angles').append(button);
  });
  for (const button of byId('sizes').children) button.onclick = () => changeSize(Number(button.textContent));
  resolution.oninput = () => changeSize(resolution.valueAsNumber);
  byId('pixels').oninput = event => {
    const input = event.target;
    if (input.value && input.validity.valid && input.valueAsNumber !== size) changeSize(input.valueAsNumber);
  };
  byId('pixels').onblur = event => {event.target.value = size};
  byId('animate').onclick = () => mode(true);
  byId('static').onclick = () => mode(false);
  clipSelect.onchange = faceSelect.onchange = () => {
    if (clipSelect.value === 'random') return shuffle(rollSeed());
    time = 0;
    setPlaying(!reduceMotion.matches);
    refresh();
  };
  byId('random').onclick = () => shuffle(rollSeed());
  byId('shuffleAgain').onclick = nextGroup;
  byId('replay').onclick = () => {if (ready) {setPlaying(true); seek(0)}};
  byId('seed').onchange = byId('seed').onblur = event => {
    if (event.target.value && event.target.validity.valid && event.target.valueAsNumber !== seed) shuffle(event.target.valueAsNumber);
    else event.target.value = seed;
  };
  byId('prev').onclick = () => advance(-1);
  byId('next').onclick = () => advance(1);
  byId('play').onclick = togglePlayback;
  byId('ground').onchange = byId('zoom').onchange = paint;
  byId('theme').onclick = () => byId('theme').setAttribute('aria-pressed', byId('stage').classList.toggle('light'));
  slider.oninput = () => {
    setPlaying(false);
    if (motion) seek(Number(slider.value));
    else changeSize(Number(slider.value));
  };
  document.addEventListener('keydown', event => {
    if (event.target.matches('input, select, button, a') || event.altKey || event.metaKey || event.ctrlKey) return;
    if (event.key === ' ' && motion) togglePlayback();
    else if (event.key === 'ArrowLeft') advance(-1);
    else if (event.key === 'ArrowRight') advance(1);
    else return;
    event.preventDefault();
  });
  document.addEventListener('visibilitychange', () => {last = 0});
  new ResizeObserver(paint).observe(byId('stage'));
  setPlaying(playing);
  await refresh();
  requestAnimationFrame(tick);
}

byId('retry').onclick = () => catalog ? refresh() : location.reload();
setup().catch(showError);
