const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000';
export const CURRENT_APP_VERSION = '0.1.0';

export interface UpdateCheckResult {
    currentVersion: string;
    latestVersion: string;
    updateAvailable: boolean;
    releaseNotes?: string;
    downloadUrl?: string;
    checkedAt: string;
}

export const updateService = {
    async checkForUpdates(): Promise<UpdateCheckResult> {
        const controller = new AbortController();
        const timer = window.setTimeout(() => controller.abort(), 6000);

        try {
            const response = await fetch(`${BASE_URL}/system/update`, {
                signal: controller.signal,
            });

            if (response.ok) {
                const data = await response.json();
                const latest = String(data.latest_version ?? data.latestVersion ?? CURRENT_APP_VERSION);
                return {
                    currentVersion: CURRENT_APP_VERSION,
                    latestVersion: latest,
                    updateAvailable: Boolean(data.update_available ?? data.updateAvailable ?? latest !== CURRENT_APP_VERSION),
                    releaseNotes: data.release_notes ?? data.releaseNotes,
                    downloadUrl: data.download_url ?? data.downloadUrl,
                    checkedAt: new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }),
                };
            }
        } catch {
        } finally {
            clearTimeout(timer);
        }

        await new Promise((resolve) => window.setTimeout(resolve, 450));

        return {
            currentVersion: CURRENT_APP_VERSION,
            latestVersion: CURRENT_APP_VERSION,
            updateAvailable: false,
            checkedAt: new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }),
        };
    },
};