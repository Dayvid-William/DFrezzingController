<script setup lang="ts">
import { computed } from 'vue';
import { Minus, Plus } from 'lucide-vue-next';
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

const displayedTemp = computed(() => formatTempValue(props.targetTemp, props.unit));

const activeColor = computed(() =>
    props.disabled ? '#71717A' : getThermalColor(props.targetTemp)
);

const canDecrease = computed(() => !props.disabled && props.targetTemp > MIN_TEMP);
const canIncrease = computed(() => !props.disabled && props.targetTemp < MAX_TEMP);

function step(delta: number) {
  const next = Math.max(MIN_TEMP, Math.min(MAX_TEMP, props.targetTemp + delta));
  if (next !== props.targetTemp) {
    emit('change', next);
  }
}

function toggleUnit() {
  emit('update:unit', props.unit === 'C' ? 'F' : 'C');
}
</script>

<template>
  <div class="horizontal-thermostat" :class="{ isOff: disabled }">
    <div class="dial-row">
      <button
          type="button"
          class="round-step-btn"
          :disabled="!canDecrease"
          aria-label="Diminuir temperatura"
          @click="step(-1)"
      >
        <Minus :size="24" />
      </button>

      <div class="temp-line">
        <span class="temp-digits" :style="{ color: activeColor }">
          {{ displayedTemp }}
        </span>
        <span class="temp-unit" :style="{ color: activeColor }">°{{ unit }}</span>
      </div>

      <button
          type="button"
          class="round-step-btn"
          :disabled="!canIncrease"
          aria-label="Aumentar temperatura"
          @click="step(1)"
      >
        <Plus :size="24" />
      </button>
    </div>

    <span class="fan-subtext">
      {{ disabled ? 'DESLIGADO' : `FAN ${FAN_LABELS[fanSpeed]}` }}
    </span>

    <!-- Seletor Celsius / Fahrenheit no lugar do botão de energia -->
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
.horizontal-thermostat {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  padding: 10px 0;
}

.horizontal-thermostat.isOff .dial-row,
.horizontal-thermostat.isOff .fan-subtext {
  opacity: 0.65;
  transition: opacity 0.2s ease;
}

.dial-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 44px;
}

.round-step-btn {
  width: 60px;
  height: 60px;
  border-radius: 50%;
  background: rgba(22, 22, 22, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: var(--text);
  display: grid;
  place-items: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease, transform 0.1s ease;
}

.round-step-btn:hover:not(:disabled) {
  border-color: var(--accent-2);
  color: var(--accent-2);
  background: rgba(30, 144, 255, 0.16);
}

.round-step-btn:active:not(:disabled) {
  transform: scale(0.94);
}

.round-step-btn:disabled {
  opacity: 0.32;
  cursor: not-allowed;
}

.temp-line {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  line-height: 1;
  user-select: none;
  min-width: 156px;
}

.temp-digits {
  font-size: 6.2rem;
  font-weight: 800;
  letter-spacing: -0.04em;
  font-variant-numeric: tabular-nums;
  text-shadow: none;
  transition: color 0.2s ease;
}

.temp-unit {
  font-size: 1.85rem;
  font-weight: 700;
  margin-top: 12px;
  margin-left: 4px;
  text-shadow: none;
  transition: color 0.2s ease;
}

.fan-subtext {
  font-size: 0.9rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--muted);
}

/* Botão Pílula Celsius / Fahrenheit */
.unit-switch-pill {
  margin-top: 4px;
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
  min-width: 46px;
  height: 30px;
  padding: 0 12px;
  border-radius: 999px;
  font-size: 0.82rem;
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
</style>