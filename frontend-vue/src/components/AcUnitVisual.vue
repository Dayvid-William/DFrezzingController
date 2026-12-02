<script setup lang="ts">
import { computed } from 'vue';
import { getThermalColor, type AcMode, type FanSpeed } from '../types/ac.ts';

const props = defineProps<{
  power: boolean;
  targetTemp: number;
  mode: AcMode;
  fanSpeed: FanSpeed;
  swing: boolean;
}>();

const flowColor = computed(() => {
  if (!props.power) return '#52525B';
  if (props.mode === 'fan') return '#1E90FF';
  return getThermalColor(props.targetTemp);
});

const flowDuration = computed(() => {
  switch (props.fanSpeed) {
    case 'high':
      return '1.1s';
    case 'medium':
      return '1.7s';
    case 'low':
      return '2.5s';
    default:
      return '1.9s';
  }
});
</script>

<template>
  <div class="ac-stage" :class="{ powered: power }">
    <div
        class="ambient-glow"
        :style="{ background: power ? flowColor : 'transparent' }"
    />

    <svg
        class="ac-svg"
        viewBox="0 0 420 175"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        role="img"
        aria-label="Representação 3D do ar-condicionado"
    >
      <defs>
        <linearGradient id="acTopGradient" x1="210" y1="14" x2="210" y2="34" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="#3E4451" />
          <stop offset="100%" stop-color="#262A33" />
        </linearGradient>

        <linearGradient id="acBodyGradient" x1="210" y1="30" x2="210" y2="112" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="#343944" />
          <stop offset="48%" stop-color="#232730" />
          <stop offset="88%" stop-color="#191C23" />
          <stop offset="100%" stop-color="#121419" />
        </linearGradient>

        <linearGradient id="acSideGradient" x1="0" y1="30" x2="0" y2="112" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="#252932" />
          <stop offset="100%" stop-color="#101216" />
        </linearGradient>

        <linearGradient id="airStreamGradient" x1="210" y1="112" x2="210" y2="170" gradientUnits="userSpaceOnUse">
          <stop offset="0%" :stop-color="flowColor" stop-opacity="0.65" />
          <stop offset="55%" :stop-color="flowColor" stop-opacity="0.22" />
          <stop offset="100%" :stop-color="flowColor" stop-opacity="0" />
        </linearGradient>

        <filter id="unitShadow" x="14" y="10" width="392" height="122" filterUnits="userSpaceOnUse">
          <feDropShadow dx="0" dy="10" stdDeviation="8" flood-color="#000000" flood-opacity="0.65" />
        </filter>
      </defs>

      <g v-if="power" class="airflow-group" :style="{ '--flow-speed': flowDuration }">
        <path
            class="air-wave wave-1"
            d="M115 114 C112 132, 102 148, 92 168"
            stroke="url(#airStreamGradient)"
            stroke-width="3"
            stroke-linecap="round"
        />
        <path
            class="air-wave wave-2"
            d="M162 114 C160 134, 155 150, 150 170"
            stroke="url(#airStreamGradient)"
            stroke-width="3.2"
            stroke-linecap="round"
        />
        <path
            class="air-wave wave-3"
            d="M210 114 C210 134, 210 150, 210 171"
            stroke="url(#airStreamGradient)"
            stroke-width="3.4"
            stroke-linecap="round"
        />
        <path
            class="air-wave wave-2"
            d="M258 114 C260 134, 265 150, 270 170"
            stroke="url(#airStreamGradient)"
            stroke-width="3.2"
            stroke-linecap="round"
        />
        <path
            class="air-wave wave-1"
            d="M305 114 C308 132, 318 148, 328 168"
            stroke="url(#airStreamGradient)"
            stroke-width="3"
            stroke-linecap="round"
        />
      </g>

      <g filter="url(#unitShadow)">
        <path
            d="M44 18 L376 18 L392 32 L28 32 Z"
            fill="url(#acTopGradient)"
        />
        <line x1="68" y1="23" x2="352" y2="23" stroke="#161920" stroke-width="1.5" stroke-dasharray="6 4" />
        <line x1="62" y1="27" x2="358" y2="27" stroke="#161920" stroke-width="1.5" stroke-dasharray="6 4" />

        <rect
            x="28"
            y="30"
            width="364"
            height="78"
            rx="14"
            fill="url(#acBodyGradient)"
            stroke="rgba(255,255,255,0.12)"
            stroke-width="1"
        />

        <path
            d="M28 42 C28 34, 34 30, 42 30 L42 108 C34 108, 28 103, 28 96 Z"
            fill="url(#acSideGradient)"
        />
        <path
            d="M392 42 C392 34, 386 30, 378 30 L378 108 C386 108, 392 103, 392 96 Z"
            fill="url(#acSideGradient)"
        />

        <line
            x1="44"
            y1="32"
            x2="376"
            y2="32"
            stroke="rgba(255,255,255,0.22)"
            stroke-width="1"
        />

        <line
            x1="42"
            y1="82"
            x2="378"
            y2="82"
            stroke="rgba(255,255,255,0.06)"
            stroke-width="1"
        />

        <rect
            x="176"
            y="50"
            width="68"
            height="22"
            rx="6"
            fill="#090A0D"
            stroke="rgba(255,255,255,0.08)"
            stroke-width="1"
        />
        <circle
            cx="188"
            cy="61"
            r="2.6"
            :fill="power ? '#00FF85' : '#3F3F46'"
        />
        <text
            x="215"
            y="65"
            text-anchor="middle"
            font-family="system-ui, -apple-system, sans-serif"
            font-size="11.5"
            font-weight="700"
            :fill="power ? flowColor : '#52525B'"
        >
          {{ power ? `${targetTemp}°C` : 'OFF' }}
        </text>

        <rect
            x="52"
            y="96"
            width="316"
            height="12"
            rx="4"
            fill="#08090C"
        />

        <rect
            x="56"
            y="102"
            width="308"
            height="5"
            rx="2.5"
            fill="#2E333E"
            stroke="rgba(255,255,255,0.14)"
            stroke-width="0.8"
            class="ac-louver"
            :class="{ open: power, swinging: power && swing }"
        />
      </g>
    </svg>
  </div>
</template>

<style scoped>
.ac-stage {
  position: relative;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px 0 0;
  overflow: hidden;
}

.ambient-glow {
  position: absolute;
  top: 38px;
  width: 240px;
  height: 54px;
  border-radius: 50%;
  filter: blur(34px);
  opacity: 0.16;
  pointer-events: none;
  transition: background-color 0.3s ease, opacity 0.3s ease;
}

.ac-svg {
  width: 100%;
  max-width: 390px;
  height: auto;
  z-index: 1;
}

.ac-louver {
  transform-origin: 210px 102px;
  transition: transform 0.35s ease, fill 0.25s ease;
}

.ac-louver.open {
  transform: translateY(4px) scaleY(0.85);
  fill: #3B4250;
}

.ac-louver.swinging {
  animation: louverSwing 2.8s ease-in-out infinite alternate;
}

.airflow-group {
  --flow-speed: 1.9s;
}

.air-wave {
  stroke-dasharray: 14 10;
  animation: airFlow var(--flow-speed) linear infinite;
}

.wave-2 {
  animation-delay: -0.45s;
}

.wave-3 {
  animation-delay: -0.9s;
}

@keyframes airFlow {
  from {
    stroke-dashoffset: 48;
  }
  to {
    stroke-dashoffset: 0;
  }
}

@keyframes louverSwing {
  0% {
    transform: translateY(2px) scaleY(0.95);
  }
  100% {
    transform: translateY(6px) scaleY(0.75);
  }
}
</style>