// Runtime UI config from the web server (app/ui-config/route.ts). No secrets.

export interface UiConfig {
  wispr_hotkey_label: string;
}

export const DEFAULT_UI_CONFIG: UiConfig = { wispr_hotkey_label: "your Wispr Flow shortcut" };

export async function fetchUiConfig(signal?: AbortSignal): Promise<UiConfig> {
  try {
    const response = await fetch("/ui-config", { cache: "no-store", signal });
    if (!response.ok) return DEFAULT_UI_CONFIG;
    const body = (await response.json()) as Partial<UiConfig>;
    return { wispr_hotkey_label: body.wispr_hotkey_label || DEFAULT_UI_CONFIG.wispr_hotkey_label };
  } catch {
    return DEFAULT_UI_CONFIG;
  }
}
