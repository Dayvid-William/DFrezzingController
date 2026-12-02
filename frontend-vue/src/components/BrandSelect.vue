<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { Check, ChevronDown } from 'lucide-vue-next';
import type { Brand, BrandOption } from '../types/auth';

const props = defineProps<{
  modelValue: Brand;
  options: BrandOption[];
}>();

const emit = defineEmits<{
  'update:modelValue': [value: Brand];
}>();

const isOpen = ref(false);
const containerRef = ref<HTMLElement | null>(null);

const selectedOption = computed(
    () => props.options.find((item) => item.id === props.modelValue) ?? props.options[0]
);

function toggleDropdown() {
  isOpen.value = !isOpen.value;
}

function selectOption(brandId: Brand) {
  emit('update:modelValue', brandId);
  isOpen.value = false;
}

function handleClickOutside(event: MouseEvent) {
  if (containerRef.value && !containerRef.value.contains(event.target as Node)) {
    isOpen.value = false;
  }
}

onMounted(() => {
  document.addEventListener('click', handleClickOutside);
});

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside);
});
</script>

<template>
  <div
      ref="containerRef"
      class="brand-select"
      @keydown.escape="isOpen = false"
  >
    <label id="brand-select-label" class="select-label">Fabricante</label>

    <button
        type="button"
        class="select-trigger"
        :class="{ open: isOpen }"
        aria-haspopup="listbox"
        :aria-expanded="isOpen"
        aria-labelledby="brand-select-label"
        @click="toggleDropdown"
    >
      <span class="selected-info">
        <span class="selected-dot" />
        <span class="selected-name">{{ selectedOption.label }}</span>
        <span class="selected-platform">{{ selectedOption.platform }}</span>
      </span>

      <ChevronDown
          :size="18"
          class="chevron-icon"
          :class="{ rotated: isOpen }"
      />
    </button>

    <Transition name="dropdown">
      <ul
          v-if="isOpen"
          class="dropdown-menu"
          role="listbox"
          aria-labelledby="brand-select-label"
      >
        <li
            v-for="option in options"
            :key="option.id"
            role="option"
            :aria-selected="option.id === modelValue"
            class="dropdown-item"
            :class="{ active: option.id === modelValue }"
            @click="selectOption(option.id)"
        >
          <div class="item-text">
            <span class="item-label">{{ option.label }}</span>
            <span class="item-platform">{{ option.platform }}</span>
          </div>

          <Check
              v-if="option.id === modelValue"
              :size="16"
              class="check-icon"
          />
        </li>
      </ul>
    </Transition>
  </div>
</template>

<style scoped>
.brand-select {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.select-label {
  font-size: 0.82rem;
  font-weight: 500;
  color: var(--muted);
}

.select-trigger {
  position: relative;
  width: 100%;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 10px 36px;
  color: var(--text);
  font-size: 0.9rem;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.select-trigger:hover,
.select-trigger.open {
  border-color: var(--accent-2);
}

.selected-info {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  max-width: 100%;
  min-width: 0;
}

.selected-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--accent-1);
  flex-shrink: 0;
}

.selected-name {
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.selected-platform {
  font-size: 0.74rem;
  color: var(--muted);
  background: rgba(255, 255, 255, 0.05);
  padding: 2px 7px;
  border-radius: 6px;
  white-space: nowrap;
  flex-shrink: 0;
}

.chevron-icon {
  position: absolute;
  right: 12px;
  color: var(--muted);
  flex-shrink: 0;
  transition: transform 0.2s ease, color 0.15s ease;
}

.select-trigger:hover .chevron-icon,
.select-trigger.open .chevron-icon {
  color: var(--accent-2);
}

.chevron-icon.rotated {
  transform: rotate(180deg);
}

.dropdown-menu {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 20;
  list-style: none;
  background: #121212;
  border: 1px solid rgba(30, 144, 255, 0.45);
  border-radius: 10px;
  padding: 5px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  box-shadow: 0 14px 30px rgba(0, 0, 0, 0.75);
  max-height: 220px;
  overflow-y: auto;
}

.dropdown-item {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 9px 32px;
  border-radius: 7px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.dropdown-item:hover {
  background: rgba(30, 144, 255, 0.15);
}

.dropdown-item.active {
  background: rgba(0, 255, 133, 0.08);
}

.item-text {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 1px;
}

.item-label {
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--text);
}

.dropdown-item:hover .item-label {
  color: var(--accent-2);
}

.dropdown-item.active .item-label {
  color: var(--accent-1);
}

.item-platform {
  font-size: 0.74rem;
  color: var(--muted);
}

.check-icon {
  position: absolute;
  right: 10px;
  color: var(--accent-1);
  flex-shrink: 0;
}

.dropdown-enter-active,
.dropdown-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}

.dropdown-enter-from,
.dropdown-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>