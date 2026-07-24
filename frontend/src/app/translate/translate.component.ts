import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';
import { ApiService } from '../services/api.service';

@Component({
  selector: 'app-translate',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './translate.component.html',
  styleUrls: ['./translate.component.css']
})
export class TranslateComponent {
  fileContent = '';
  translatedContent = '';
  translatedIsFiche = false;
  fileName = '';
  translating = false;
  downloading = false;
  errorMessage = '';
  selectedFile: File | null = null;

  constructor(
    public themeService: ThemeService,
    private router: Router,
    private api: ApiService
  ) { }

  toggleTheme(): void {
    this.themeService.toggle();
  }

  goBack(): void {
    this.router.navigate(['/selector']);
  }

  clearFile(): void {
    this.fileName = '';
    this.fileContent = '';
    this.translatedContent = '';
    this.translatedIsFiche = false;
    this.errorMessage = '';
    this.selectedFile = null;
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;

    this.fileName = file.name;
    this.selectedFile = file;
    this.translatedContent = '';
    this.errorMessage = '';

    const reader = new FileReader();
    reader.onload = (e) => {
      this.fileContent = (e.target?.result as string) ?? '';
    };
    reader.readAsText(file);
  }

  async onTranslate(): Promise<void> {
    if (!this.selectedFile) return;

    this.translating = true;
    this.errorMessage = '';

    try {
      const result = await this.api.translate(this.selectedFile);
      this.translatedContent = result.translated;
      this.translatedIsFiche = result.isFiche;
    } catch (error) {
      this.errorMessage = error instanceof Error
        ? error.message
        : 'Une erreur est survenue pendant la traduction.';
      this.translatedContent = '';
      this.translatedIsFiche = false;
    } finally {
      this.translating = false;
    }
  }

  async onDownload(): Promise<void> {
    if (!this.translatedContent) return;

    this.downloading = true;
    this.errorMessage = '';

    try {
      const blob = await this.api.downloadTranslationPdf(
        this.translatedContent,
        this.fileName,
        this.translatedIsFiche
      );
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      const baseName = this.fileName.replace(/\.[^/.]+$/, '') || 'cours';
      a.href = url;
      a.download = `${baseName}_en.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      this.errorMessage = error instanceof Error
        ? error.message
        : 'Une erreur est survenue pendant le téléchargement du PDF.';
    } finally {
      this.downloading = false;
    }
  }
}
