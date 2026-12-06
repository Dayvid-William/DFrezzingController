<script setup lang="ts">
import { computed, ref } from 'vue';
import { Minus, Plus } from 'lucide-vue-next';
import TemperatureArcDial from './TemperatureArcDial.vue';
import {
  formatTempValue,
  getThermalColor,
  MAX_TEMP,
  MIN_TEMP,
  type FanSpeed,
  type TempUnit,
} from '../types/ac';

const props = defineProps<{
  targetTemp: number;
  fanSpeed: FanSpeed;
  unit: TempUnit;
  disabled: boolean;
}>();

const emit = defineEmits<{
  change: [newTempCelsius: number];
  'update:unit': [newUnit: TempUnit];
}>();

const FAN_LABELS: Record<FanSpeed, string> = {
  auto: 'Auto',
  low: 'Baixa',
  medium: 'Média',
  high: 'Alta',
};

const previewTemp = ref<number | null>(null);

const effectiveTemp = computed(() =>
    previewTemp.value !== null ? previewTemp.value : props.targetTemp
);

const displayedTemp = computed(() =>
    formatTempValue(effectiveTemp.value, props.unit)
);

const activeColor = computed(() =>
    props.disabled ? '#71717A' : getThermalColor(effectiveTemp.value)
);

const circleGradientBackground = computed(() => {
  if (props.disabled) {
    return 'radial-gradient(circle at 50% 45%, rgba(113, 113, 122, 0.12) 0%, rgba(22, 22, 22, 0.78) 72%, rgba(15, 15, 15, 0.92) 100%)';
  }
  return `radial-gradient(circle at 50% 35%, ${activeColor.value}44 0%, ${activeColor.value}1A 48%, rgba(18, 20, 26, 0.88) 78%, rgba(13, 13, 13, 0.96) 100%)`;
});

const tempNumberStyle = computed(() => {
  if (props.disabled) {
    return {
      color: '#71717A',
      backgroundImage: 'none',
      WebkitBackgroundClip: 'border-box',
      WebkitTextFillColor: '#71717A',
    };
  }

  return {
    color: 'transparent',
    backgroundImage: `linear-gradient(180deg, #FFFFFF 10%, ${activeColor.value} 95%)`,
    WebkitBackgroundClip: 'text',
    WebkitTextFillColor: 'transparent',
  };
});

const canDecrease = computed(() => !props.disabled && effectiveTemp.value > MIN_TEMP);
const canIncrease = computed(() => !props.disabled && effectiveTemp.value < MAX_TEMP);

function step(delta: number) {
  const next = Math.max(MIN_TEMP, Math.min(MAX_TEMP, effectiveTemp.value + delta));
  if (next !== props.targetTemp) {
    emit('change', next);
  }
}

function toggleUnit() {
  emit('update:unit', props.unit === 'C' ? 'F' : 'C');
}
</script>

<template>
  <div class="radial-thermostat" :class="{ isOff: disabled }">
    <div class="dial-stage">
      <!-- Gradiente restrito apenas ao interior do círculo -->
      <div
          class="dial-backdrop-disc"
          :style="{ background: circleGradientBackground }"
      />

      <TemperatureArcDial
          :target-temp="targetTemp"
          :unit="unit"
          :disabled="disabled"
          @preview="(temp) => { previewTemp = temp; }"
          @change="(temp) => emit('change', temp)"
      />

      <div class="dial-center-stack">
        <button
            type="button"
            class="inner-step-btn"
            :disabled="!canIncrease"
            aria-label="Aumentar temperatura"
            @click="step(1)"
        >
          <Plus :size="20" />
        </button>

        <div class="temp-readout">
          <span class="temp-digits" :style="tempNumberStyle">
            {{ displayedTemp }}
          </span>
          <span class="temp-unit" :style="tempNumberStyle">°{{ unit }}</span>
        </div>

        <span class="fan-subtext">
          {{ disabled ? 'DESLIGADO' : `FAN ${FAN_LABELS[fanSpeed]}` }}
        </span>

        <button
            type="button"
            class="inner-step-btn"
            :disabled="!canDecrease"
            aria-label="Diminuir temperatura"
            @click="step(-1)"
        >
          <Minus :size="20" />
        </button>
      </div>
    </div>

    <button
        type="button"
        class="unit-switch-pill"
        :title="`Alternar para ${unit === 'C' ? 'Fahrenheit (°F)' : 'Celsius (°C)'}`"
        @click="toggleUnit"
    >
      <span class="unit-option" :class="{ active: unit === 'C' }">°C</span>
      <span class="unit-option" :class="{ active: unit === 'F' }">°F</span>
    </button>
  </div>
</template>

<style scoped>
.radial-thermostat {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.radial-thermostat.isOff .dial-center-stack {
  opacity: 0.65;
  transition: opacity 0.2s ease;
}

.dial-stage {
  position: relative;
  width: 340px;
  height: 340px;
  display: flex;
  align-items: center;
  justify-content: center;
  user-select: none;
}

.dial-backdrop-disc {
  position: absolute;
  z-index: 1;
  left: 204px;
  top: 170px;
  transform: translate(-50%, -50%);
  width: 272px;
  height: 272px;
  border-radius: 50%;
  pointer-events: none;
  transition: background 0.25s ease;
}

.dial-center-stack {
  position: absolute;
  z-index: 3;
  left: 204px;
  top: 170px;
  transform: translate(-50%, -50%);
  width: 156px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  pointer-events: none;
}

.inner-step-btn {
  pointer-events: auto;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: var(--text);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease, transform 0.1s ease;
}

.inner-step-btn:hover:not(:disabled) {
  border-color: var(--accent-2);
  color: var(--accent-2);
  background: rgba(30, 144, 255, 0.18);
}

.inner-step-btn:active:not(:disabled) {
  transform: scale(0.93);
}

.inner-step-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.temp-readout {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  line-height: 0.95;
  margin-top: 2px;
}

.temp-digits {
  font-size: 4.4rem;
  font-weight: 800;
  letter-spacing: -0.04em;
  font-variant-numeric: tabular-nums;
  background-clip: text;
  transition: background-image 0.2s ease, color 0.2s ease;
}

.temp-unit {
  font-size: 1.3rem;
  font-weight: 700;
  margin-top: 6px;
  margin-left: 3px;
  background-clip: text;
  transition: background-image 0.2s ease, color 0.2s ease;
}

.fan-subtext {
  font-size: 0.8rem;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--muted);
  text-align: center;
  margin-bottom: 2px;
}

.unit-switch-pill {
  margin-left: 68px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border-radius: 999px;
  background: rgba(22, 22, 22, 0.85);
  border: 1px solid rgba(255, 255, 255, 0.12);
  cursor: pointer;
  transition: border-color 0.15s ease;
}

.unit-switch-pill:hover {
  border-color: var(--accent-2);
}

.unit-option {
  min-width: 44px;
  height: 28px;
  padding: 0 11px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 700;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.unit-option.active {
  background: var(--accent-2);
  color: #FFFFFF;
}

@media (max-width: 720px) {
  .dial-stage {
    width: 260px;
    height: 280px;
  }

  .dial-backdrop-disc {
    left: 156px;
    top: 140px;
    width: 210px;
    height: 210px;
  }

  .dial-center-stack {
    left: 156px;
    top: 140px;
    width: 132px;
    gap: 8px;
  }

  .unit-switch-pill {
    margin-left: 52px;
  }

  .temp-digits {
    font-size: 3.5rem;
  }
}
</style>