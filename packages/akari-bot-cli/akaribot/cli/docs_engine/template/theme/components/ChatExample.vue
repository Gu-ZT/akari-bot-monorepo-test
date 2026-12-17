<script setup lang="ts">
import { computed, ref } from "vue";
import { resolveSiteLink } from "./generated";

interface ChatMessage {
  role: string;
  text: string;
  markdown?: boolean;
}

interface ChatCard {
  title: string;
  description?: string;
  url?: string;
  image?: string;
  domain?: string;
}

interface ChatButton {
  label: string;
  reply?: string | readonly string[];
  messages?: readonly ChatMessage[];
  loading?: string;
  buttons?: readonly ChatButton[];
  dismiss?: boolean;
}

const props = withDefaults(
  defineProps<{
    log?: string[];
    messages?: ChatMessage[];
    caption?: string;
    botAvatar?: string;
    buttons?: ChatButton[];
    imageWidth?: number;
    card?: ChatCard | null;
    oneShot?: boolean;
  }>(),
  {
    log: () => [],
    messages: () => [],
    caption: "",
    botAvatar: "",
    buttons: () => [],
    imageWidth: 0,
    card: null,
    oneShot: false,
  },
);

interface Bubble {
  role: "user" | "bot" | "divider";
  text: string;
  markdown?: boolean;
}

const DIVIDER_WAVE = /^[〰~～\s\uFE0F]+$/u;
const DIVIDER_WAVE_LABEL = /^(?:[〰~～]\uFE0F?){3,}\s*(.+?)\s*(?:[〰~～]\uFE0F?){3,}$/u;
const DIVIDER_DASH_LABEL = /^-{3,}\s*(.+?)\s*-{3,}$/;

function parseDivider(line: string): string | null {
  const text = line.trim();
  if (DIVIDER_WAVE.test(text) && text.replace(/[\s\uFE0F]/gu, "").length >= 3) {
    return "";
  }
  const labeled = DIVIDER_WAVE_LABEL.exec(text) ?? DIVIDER_DASH_LABEL.exec(text);
  if (labeled) {
    const label = labeled[1].trim();
    if (label && !/^[-\s]+$/.test(label)) return label;
  }
  return null;
}

function buildBubbles(
  log: readonly string[] = [],
  messages: readonly ChatMessage[] = [],
): Bubble[] {
  if (messages.length) {
    return splitTrailingImages(
      messages
        .filter((message) => message.role === "divider" || message.text.trim())
        .map((message) => ({
          role:
            message.role === "divider"
              ? ("divider" as const)
              : message.role === "user"
                ? ("user" as const)
                : ("bot" as const),
          text: message.role === "divider" ? (message.text ?? "").trim() : message.text,
          ...(message.markdown === true ? { markdown: true } : {}),
        })),
    );
  }

  const result: Bubble[] = [];
  for (const raw of log) {
    const line = raw.trimEnd();
    if (!line.trim()) continue;
    const divider = parseDivider(line);
    if (divider !== null) {
      result.push({ role: "divider", text: divider });
      continue;
    }
    const user = /^(?:用户|user)\s*[：:]\s*/i.exec(line);
    const bot = /^(?:机器人|bot)\s*[：:]\s*/i.exec(line);
    if (user) {
      result.push({ role: "user", text: line.slice(user[0].length) });
    } else if (bot) {
      result.push({ role: "bot", text: line.slice(bot[0].length) });
    } else if (result.length && result[result.length - 1].role !== "divider") {
      result[result.length - 1].text += `\n${line}`;
    } else {
      result.push({ role: "bot", text: line.trimStart() });
    }
  }
  return splitTrailingImages(result);
}

const baseBubbles = computed(() => buildBubbles(props.log, props.messages));

interface ActionGroup {
  id: number;
  parent: number;
  bubbles: Bubble[];
  buttons: ChatButton[];
}

const groups = ref<ActionGroup[]>([]);
const hiddenBaseFrom = ref<number | null>(null);
const completed = ref<Set<string>>(new Set());
let nextGroup = 0;

interface TimelineBubble extends Bubble {
  key: string;
  groupId: number;
  actions: readonly ChatButton[];
}

const timeline = computed<TimelineBubble[]>(() => {
  const items: TimelineBubble[] = [];
  const visible = baseBubbles.value
    .map((bubble, index) => ({ bubble, index }))
    .filter(({ index }) => hiddenBaseFrom.value === null || index < hiddenBaseFrom.value);

  visible.forEach(({ bubble, index }, visibleIndex) => {
    items.push({
      ...bubble,
      key: `base-${index}`,
      groupId: 0,
      actions:
        bubble.role === "bot" && visibleIndex === visible.length - 1 ? props.buttons : [],
    });
  });

  for (const group of groups.value) {
    group.bubbles.forEach((bubble, index) => {
      items.push({
        ...bubble,
        key: `group-${group.id}-${index}`,
        groupId: group.id,
        actions: index === group.bubbles.length - 1 ? group.buttons : [],
      });
    });
  }
  return items;
});

const canReset = computed(
  () => groups.value.length > 0 || hiddenBaseFrom.value !== null,
);

const imageWidthStyle = computed<Record<string, string> | undefined>(() =>
  props.imageWidth > 0
    ? { "--chat-example-image-width": `${props.imageWidth}px` }
    : undefined,
);

const hasContent = computed(() => timeline.value.length > 0 || Boolean(props.card));

function actionKey(groupId: number, index: number): string {
  return `${groupId}:${index}`;
}

function removeGroup(groupId: number): void {
  const removed = new Set<number>([groupId]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const group of groups.value) {
      if (!removed.has(group.id) && removed.has(group.parent)) {
        removed.add(group.id);
        changed = true;
      }
    }
  }
  groups.value = groups.value.filter((group) => !removed.has(group.id));
}

function dismissResponse(groupId: number): void {
  if (groupId !== 0) {
    removeGroup(groupId);
    return;
  }
  let lastUser = -1;
  baseBubbles.value.forEach((bubble, index) => {
    if (bubble.role === "user") lastUser = index;
  });
  hiddenBaseFrom.value = lastUser + 1;
  groups.value = [];
}

function runAction(button: ChatButton, groupId: number, index: number): void {
  const key = actionKey(groupId, index);
  if (completed.value.has(key)) return;
  if (button.dismiss) {
    dismissResponse(groupId);
    completed.value = new Set(completed.value).add(key);
    return;
  }
  if (props.oneShot) {
    const group = groupId === 0 ? null : groups.value.find((item) => item.id === groupId);
    const siblings = groupId === 0 ? props.buttons : (group?.buttons ?? []);
    const next = new Set(completed.value);
    siblings.forEach((_, sibling) => next.add(actionKey(groupId, sibling)));
    completed.value = next;
  }
  const reply =
    typeof button.reply === "string" ? [button.reply] : (button.reply ?? []);
  const appended = buildBubbles(reply, button.messages ?? []);
  groups.value = [
    ...groups.value,
    {
      id: ++nextGroup,
      parent: groupId,
      bubbles: appended,
      buttons: [...(button.buttons ?? [])],
    },
  ];
  completed.value = new Set(completed.value).add(key);
}

function resetExample(): void {
  groups.value = [];
  hiddenBaseFrom.value = null;
  completed.value = new Set();
}

interface Segment {
  text?: string;
  code?: boolean;
  image?: { src: string; alt: string; natural?: boolean };
}

function segments(text: string): Segment[] {
  const result: Segment[] = [];
  const pattern = /`([^`]*)`|!\[([^\]]*)\]\(([^)\s]+)\)(\{natural\})?/g;
  let last = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text))) {
    if (match.index > last) result.push({ text: text.slice(last, match.index) });
    if (match[1] !== undefined) {
      result.push({ text: match[1], code: true });
    } else {
      result.push({
        image: { alt: match[2], src: match[3], natural: match[4] !== undefined },
      });
    }
    last = match.index + match[0].length;
  }
  if (last < text.length) result.push({ text: text.slice(last) });
  return result;
}

function isImageOnly(text: string): boolean {
  const parts = segments(text).filter(
    (segment) => segment.text === undefined || segment.text.trim() !== "",
  );
  return parts.length > 0 && parts.every((segment) => segment.image !== undefined);
}

function segmentSource(segment: Segment): string {
  if (segment.image) {
    const marker = segment.image.natural ? "{natural}" : "";
    return `![${segment.image.alt}](${segment.image.src})${marker}`;
  }
  if (segment.code) return `\`${segment.text ?? ""}\``;
  return segment.text ?? "";
}

function splitTrailingImages(bubbles: Bubble[]): Bubble[] {
  const split: Bubble[] = [];
  for (const bubble of bubbles) {
    if (bubble.role === "divider") {
      split.push(bubble);
      continue;
    }
    const parts = segments(bubble.text);
    let end = parts.length;
    const images: { src: string; alt: string; natural?: boolean }[] = [];
    while (end > 0) {
      const part = parts[end - 1];
      if (part.image) {
        images.unshift(part.image);
        end -= 1;
        continue;
      }
      if (part.text !== undefined && part.text.trim() === "" && images.length) {
        end -= 1;
        continue;
      }
      break;
    }
    if (!images.length || end === 0) {
      split.push(bubble);
      continue;
    }
    const text = parts.slice(0, end).map(segmentSource).join("").trimEnd();
    if (!text) {
      split.push(bubble);
      continue;
    }
    split.push(
      { role: bubble.role, text, ...(bubble.markdown ? { markdown: true } : {}) },
      {
        role: bubble.role,
        text: images
          .map(
            (image) =>
              `![${image.alt}](${image.src})${image.natural ? "{natural}" : ""}`,
          )
          .join("\n"),
        ...(bubble.markdown ? { markdown: true } : {}),
      },
    );
  }
  return split;
}
</script>

<template>
  <section v-if="hasContent" class="chat-example" :style="imageWidthStyle">
    <div v-if="props.caption || props.buttons.length" class="chat-example__header">
      <p v-if="props.caption" class="chat-example__caption">{{ props.caption }}</p>
      <button
        v-if="props.buttons.length"
        type="button"
        class="chat-example__reset"
        :disabled="!canReset"
        @click="resetExample"
      >
        重置
      </button>
    </div>
    <template v-for="bubble in timeline" :key="bubble.key">
      <div
        v-if="bubble.role === 'divider'"
        class="chat-example__divider"
        role="separator"
        :aria-label="bubble.text || '一段时间过去'"
      >
        <span class="chat-example__divider-rule"></span>
        <span v-if="bubble.text" class="chat-example__divider-label">{{ bubble.text }}</span>
        <span v-else class="chat-example__divider-wave" aria-hidden="true">〰〰〰</span>
        <span class="chat-example__divider-rule"></span>
      </div>
      <div v-else class="chat-example__row" :class="`chat-example__row--${bubble.role}`">
        <div
          class="chat-example__bubble"
          :class="{ 'chat-example__bubble--image': isImageOnly(bubble.text) }"
        >
          <span class="chat-example__role">{{ bubble.role === "user" ? "用户" : "机器人" }}</span>
          <span v-for="(segment, segmentIndex) in segments(bubble.text)" :key="segmentIndex">
            <code v-if="segment.code">{{ segment.text }}</code>
            <a
              v-else-if="segment.image"
              class="chat-example__image"
              :class="{ 'chat-example__image--natural': segment.image.natural }"
              :href="resolveSiteLink(segment.image.src)"
              target="_blank"
              rel="noreferrer"
            >
              <img
                :src="resolveSiteLink(segment.image.src)"
                :alt="segment.image.alt"
                loading="lazy"
              />
            </a>
            <template v-else>{{ segment.text }}</template>
          </span>
        </div>
      </div>
      <div v-if="bubble.actions.length" class="chat-example__buttons" role="group">
        <button
          v-for="(button, buttonIndex) in bubble.actions"
          :key="buttonIndex"
          type="button"
          class="chat-example__button"
          :disabled="completed.has(actionKey(bubble.groupId, buttonIndex))"
          @click="runAction(button, bubble.groupId, buttonIndex)"
        >
          {{ button.label }}
        </button>
      </div>
    </template>
    <div v-if="props.card" class="chat-example__row chat-example__row--bot">
      <div class="chat-example__bubble chat-example__card">
        <strong class="chat-example__card-title">{{ props.card.title }}</strong>
        <p v-if="props.card.description" class="chat-example__card-desc">
          {{ props.card.description }}
        </p>
      </div>
    </div>
  </section>
</template>
