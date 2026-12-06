<script setup lang="ts">
import { computed, ref } from 'vue';
import {
  formatTempValue,
  getThermalColor,
  MAX_TEMP,
  MIN_TEMP,
  type TempUnit,
} from '../types/ac';

const props = defineProps<{
  targetTemp: number;
  unit: TempUnit;
  disabled: boolean;
}>();

const emit = defineEmits<{
  change: [newTempCelsius: number];
  preview: [previewTempCelsius: number | null];
}>();

// Semicírculo posicionado à direita do estágio para alinhar com a borda do botão de logout
const SVG_WIDTH = 340;
const SVG_HEIGHT = 340;
const CENTER_X = 204;
const CENTER_Y = 170;
const RADIUS = 136;

const svgRef = ref<SVGSVGElement | null>(null);
const isDragging = ref(false);
const dragTemp = ref<number | null>(null);

const effectiveTemp = computed(() =>
    dragTemp.value !== null ? dragTemp.value : props.targetTemp
);

const minLabel = computed(() => `${formatTempValue(MIN_TEMP, props.unit)}°${props.unit}`);
const maxLabel = computed(() => `${formatTempValue(MAX_TEMP, props.unit)}°${props.unit}`);

const activeColor = computed(() =>
    props.disabled ? '#71717A' : getThermalColor(effectiveTemp.value)
);

const progressRatio = computed(() => {
  const clamped = Math.max(MIN_TEMP, Math.min(MAX_TEMP, effectiveTemp.value));
  return (clamped - MIN_TEMP) / (MAX_TEMP - MIN_TEMP);
});

// 90° (base, 16°C) -> 180° (borda esquerda do círculo) -> 270° (topo, 30°C)
const currentAngleDeg = computed(() => 90 + progressRatio.value * 180);

function polarToCartesian(cx: number, cy: number, r: number, angleDeg: number) {
  const rad = (angleDeg * Math.PI) / 180;
  return {
    x: cx + r * Math.cos(rad),
    y: cy + r * Math.sin(rad),
  };
}

const bottomPoint = computed(() => polarToCartesian(CENTER_X, CENTER_Y, RADIUS, 90));
const topPoint = computed(() => polarToCartesian(CENTER_X, CENTER_Y, RADIUS, 270));
const thumbPoint = computed(() =>
    polarToCartesian(CENTER_X, CENTER_Y, RADIUS, currentAngleDeg.value)
);

const trackArcPath = computed(() => {
  const start = bottomPoint.value;
  const end = topPoint.value;
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${RADIUS} ${RADIUS} 0 0 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
});

const activeArcPath = computed(() => {
  const start = bottomPoint.value;
  const end = thumbPoint.value;
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${RADIUS} ${RADIUS} 0 0 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
});

function tempFromPointerEvent(event: PointerEvent): number {
  const svg = svgRef.value;
  if (!svg) return props.targetTemp;

  const rect = svg.getBoundingClientRect();
  const scaleX = SVG_WIDTH / rect.width;
  const scaleY = SVG_HEIGHT / rect.height;

  const x = (event.clientX - rect.left) * scaleX;
  const y = (event.clientY - rect.top) * scaleY;

  const dx = x - CENTER_X;
  const dy = y - CENTER_Y;

  let deg = (Math.atan2(dy, dx) * 180) / Math.PI;
  if (deg < 0) deg += 360;

  let clampedDeg = deg;
  if (deg < 90 || deg > 270) {
    clampedDeg = dy >= 0 ? 90 : 270;
  }

  const ratio = (clampedDeg - 90) / 180;
  return Math.round(MIN_TEMP + ratio * (MAX_TEMP - MIN_TEMP));
}

function updateDragTemp(nextTemp: number) {
  dragTemp.value = nextTemp;
  emit('preview', nextTemp);
}

function handlePointerDown(event: PointerEvent) {
  if (props.disabled) return;
  const target = event.currentTarget as Element | null;
  target?.setPointerCapture?.(event.pointerId);

  isDragging.value = true;
  updateDragTemp(tempFromPointerEvent(event));
}

function handlePointerMove(event: PointerEvent) {
  if (!isDragging.value || props.disabled) return;
  updateDragTemp(tempFromPointerEvent(event));
}

function handlePointerUp(event: PointerEvent) {
  if (!isDragging.value) return;
  const target = event.currentTarget as Element | null;
  if (target?.hasPointerCapture?.(event.pointerId)) {
    target.releasePointerCapture(event.pointerId);
  }

  const finalTemp = dragTemp.value;
  isDragging.value = false;
  dragTemp.value = null;
  emit('preview', null);

  if (finalTemp !== null && finalTemp !== props.targetTemp && !props.disabled) {
    emit('change', finalTemp);
  }
}
</script>

<template>
  <svg
      ref="svgRef"
      class="dial-svg"
      :viewBox="`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`"
      role="slider"
      :aria-label="`Temperatura alvo em graus ${unit === 'C' ? 'Celsius' : 'Fahrenheit'}`"
      :aria-valuemin="formatTempValue(MIN_TEMP, unit)"
      :aria-valuemax="formatTempValue(MAX_TEMP, unit)"
      :aria-valuenow="formatTempValue(effectiveTemp, unit)"
      :aria-disabled="disabled"
  >
    <!-- 1. Rótulos das extremidades -->
    <text
        :x="topPoint.x + 10"
        :y="topPoint.y + 4"
        class="arc-bound-label"
    >
      {{ maxLabel }}
    </text>

    <text
        :x="bottomPoint.x + 10"
        :y="bottomPoint.y + 4"
        class="arc-bound-label"
    >
      {{ minLabel }}
    </text>

    <!-- 2. Trilha base inativa (camada inferior) -->
    <path
        :d="trackArcPath"
        fill="none"
        stroke="rgba(255, 255, 255, 0.14)"
        stroke-width="6"
        stroke-linecap="round"
    />

    <!-- 3. Arco de progresso ativo -->
    <path
        v-if="progressRatio > 0"
        :d="activeArcPath"
        fill="none"
        :stroke="disabled ? 'rgba(255, 255, 255, 0.28)' : activeColor"
        stroke-width="6"
        stroke-linecap="round"
        class="arc-progress"
        :class="{ noTransition: isDragging }"
    />

    <!-- 4. Área invisível ampliada para toque/clique na trilha -->
    <path
        :d="trackArcPath"
        fill="none"
        stroke="transparent"
        stroke-width="34"
        stroke-linecap="round"
        :class="disabled ? 'cursor-disabled' : 'cursor-grab'"
        @pointerdown="handlePointerDown"
        @pointermove="handlePointerMove"
        @pointerup="handlePointerUp"
        @pointercancel="handlePointerUp"
    />

    <!-- 5. Marcador circular (thumb) sempre por cima da barra -->
    <g
        :transform="`translate(${thumbPoint.x.toFixed(2)}, ${thumbPoint.y.toFixed(2)})`"
        class="thumb-group"
        :class="[{ noTransition: isDragging }, disabled ? 'cursor-disabled' : 'cursor-grab']"
        @pointerdown="handlePointerDown"
        @pointermove="handlePointerMove"
        @pointerup="handlePointerUp"
        @pointercancel="handlePointerUp"
    >
      <circle
          r="14"
          fill="#0F141A"
          :stroke="disabled ? '#71717A' : activeColor"
          stroke-width="5"
      />
      <circle
          r="4"
          :fill="disabled ? '#71717A' : '#FFFFFF'"
      />
    </g>
  </svg>
</template>

<style scoped>
.dial-svg {
  position: relative;
  z-index: 2;
  width: 100%;
  height: 100%;
  overflow: visible;
  touch-action: none;
}

.arc-bound-label {
  fill: var(--muted);
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.arc-progress {
  transition: stroke 0.2s ease;
}

.thumb-group {
  transition: transform 0.14s ease-out;
}

.noTransition {
  transition: none !important;
}

.cursor-grab {
  cursor: grab;
}

.cursor-grab:active {
  cursor: grabbing;
}

.cursor-disabled {
  cursor: not-allowed;
}
</style>