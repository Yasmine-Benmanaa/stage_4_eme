import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ApiService } from '../services/api.service';
import { ThemeService } from '../services/theme.service';

@Component({
    selector: 'app-selector',
    standalone: true,
    imports: [CommonModule],
    templateUrl: './selector.component.html',
    styleUrls: ['./selector.component.css']
})
export class SelectorComponent {
    files: File[] = [];
    result: any = null;
    loading = false;
    isDragOver = false;

    constructor(
        private api: ApiService,
        public themeService: ThemeService,
        private router: Router
    ) { }

    toggleTheme(): void {
        this.themeService.toggle();
    }

    navigateToTranslate(): void {
        this.router.navigate(['/translate']);
    }

    onFiles(event: Event) {
        const input = event.target as HTMLInputElement;
        if (input.files?.length) {
            this.files = [...this.files, ...Array.from(input.files)];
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
            this.files = [...this.files, ...Array.from(event.dataTransfer.files)];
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
        this.loading = true;
        this.result = null;
        try {
            const res = await this.api.generate(this.files);
            this.result = res;

            const firstFile = this.files[0];
            const baseName = firstFile.name.substring(0, firstFile.name.lastIndexOf('.')) || 'module';
            const cleanName = baseName.toLowerCase().replace(/[^a-z0-9_]/gi, '_');
            const downloadName = `fiche_module_${cleanName}.md`;

            const markdownContent = res.markdown || '';
            const blob = new Blob([markdownContent], { type: 'text/markdown;charset=utf-8' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = downloadName;
            a.click();
            window.URL.revokeObjectURL(url);
        } catch (err) {
            console.error(err);
            alert('Erreur lors de la génération');
        } finally {
            this.loading = false;
        }
    }
}
