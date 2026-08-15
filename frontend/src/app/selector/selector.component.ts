import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ApiService } from '../services/api.service';
import { ThemeService } from '../services/theme.service';
import { AuthService } from '../services/auth.service';
import { incrementStat, addActivityEntry } from '../profile/profile.component';

@Component({
    selector: 'app-selector',
    standalone: true,
    imports: [CommonModule, FormsModule],
    templateUrl: './selector.component.html',
    styleUrls: ['./selector.component.css']
})
export class SelectorComponent {
    files: File[] = [];
    subjectName: string = '';
    result: any = null;
    loading = false;
    isDragOver = false;

    constructor(
        private api: ApiService,
        public themeService: ThemeService,
        private router: Router,
        public auth: AuthService
    ) { }

    toggleTheme(): void {
        this.themeService.toggle();
    }

    navigateToTranslate(): void {
        this.router.navigate(['/translate']);
    }

    navigateTo(path: string): void {
        this.router.navigate([path]);
    }

    private sortFiles(files: File[]): File[] {
        return [...files].sort((a, b) =>
            a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' })
        );
    }

    onFiles(event: Event) {
        const input = event.target as HTMLInputElement;
        if (input.files?.length) {
            this.files = this.sortFiles([...this.files, ...Array.from(input.files)]);
            input.value = '';
        }
    }

    onDragOver(event: DragEvent) {
        event.preventDefault();
        this.isDragOver = true;
    }

    onDragLeave(event: DragEvent) {
        event.preventDefault();
        this.isDragOver = false;
    }

    onDrop(event: DragEvent) {
        event.preventDefault();
        this.isDragOver = false;
        if (event.dataTransfer?.files?.length) {
            this.files = this.sortFiles([...this.files, ...Array.from(event.dataTransfer.files)]);
        }
    }

    removeFile(index: number) {
        this.files = this.files.filter((_, i) => i !== index);
    }

    clearFiles() {
        this.files = [];
        this.result = null;
    }

    formatSize(bytes: number): string {
        if (bytes < 1024) return `${bytes} o`;
        if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} Ko`;
        return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`;
    }

    async generate() {
        if (!this.files.length) return;
        if (!this.subjectName.trim()) {
            alert('Veuillez saisir le nom de la matière avant de générer.');
            return;
        }
        this.loading = true;
        this.result = null;
        try {
            const zipBlob = await this.api.generateDownload(this.files, this.subjectName.trim());
            const cleanName = this.subjectName.trim().toLowerCase().replace(/[^a-z0-9]/gi, '_');
            const downloadName = `fiche_module_${cleanName}.zip`;
            const url = window.URL.createObjectURL(zipBlob);
            const a = document.createElement('a');
            a.href = url;
            a.download = downloadName;
            a.click();
            window.URL.revokeObjectURL(url);
            // Incrémenter le compteur de générations dans localStorage
            incrementStat('generations');
            addActivityEntry('📝', 'Génération fiche module');
        } catch (err) {
            console.error(err);
            alert('Erreur lors de la génération');
        } finally {
            this.loading = false;
        }
    }
}
