import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';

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
  fileName = '';
  translating = false;

  constructor(
    public themeService: ThemeService,
    private router: Router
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
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;

    this.fileName = file.name;
    const reader = new FileReader();
    reader.onload = (e) => {
      this.fileContent = e.target?.result as string;
      this.translatedContent = '';
    };
    reader.readAsText(file);
  }

  translateText(text: string): string {
    return text.split('').reverse().join('');
  }

  onTranslate(): void {
    if (!this.fileContent) return;
    this.translating = true;
    try {
      this.translatedContent = this.translateText(this.fileContent);
    } finally {
      this.translating = false;
    }
  }

  onDownload(): void {
    if (!this.translatedContent) return;
    const blob = new Blob([this.translatedContent], { type: 'text/plain;charset=utf-8' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    const baseName = this.fileName.replace(/\.[^/.]+$/, '') || 'cours';
    a.href = url;
    a.download = `${baseName}_en.txt`;
    a.click();
    window.URL.revokeObjectURL(url);
  }
}
