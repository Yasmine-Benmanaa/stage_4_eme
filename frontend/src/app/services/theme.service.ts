import { Injectable } from '@angular/core';

export type Theme = 'light' | 'dark';

@Injectable({ providedIn: 'root' })
export class ThemeService {
    private readonly storageKey = 'smg-theme';
    private darkModeActive = false;

    get isDarkMode(): boolean {
        return this.darkModeActive;
    }

    init(): void {
        const saved = localStorage.getItem(this.storageKey) as Theme | null;
        const theme = saved ?? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
        this.apply(theme);
    }

    toggle(): void {
        this.apply(this.darkModeActive ? 'light' : 'dark');
    }

    private apply(theme: Theme): void {
        document.documentElement.setAttribute('data-theme', theme);
        localStorage.setItem(this.storageKey, theme);
        this.darkModeActive = theme === 'dark';
    }
}
