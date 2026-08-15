import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';
import { FormsModule } from '@angular/forms';
import { ApiService, AuditReport, AuditError } from '../services/api.service';
import { AuthService } from '../services/auth.service';
import { incrementStat, addActivityEntry } from '../profile/profile.component';

@Component({
  selector: 'app-audit',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './audit.component.html',
  styleUrls: ['./audit.component.css']
})
export class AuditComponent {
  selectedFile: File | null = null;
  fileName = '';
  isDragOver = false;
  analyzing = false;
  lastError = '';

  auditReport: AuditReport | null = null;

  // Filtres
  selectedSeverityFilter: 'ALL' | 'HIGH' | 'MEDIUM' | 'LOW' = 'ALL';
  selectedCategoryFilter: string = 'ALL';

  constructor(
    public themeService: ThemeService,
    private router: Router,
    private api: ApiService,
    public auth: AuthService
  ) { }

  toggleTheme(): void {
    this.themeService.toggle();
  }

  navigateTo(path: string): void {
    this.router.navigate([path]);
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isDragOver = true;
  }

  onDragLeave(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isDragOver = false;
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isDragOver = false;
    const files = event.dataTransfer?.files;
    if (files && files.length > 0) {
      this.handleFile(files[0]);
    }
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files.length > 0) {
      this.handleFile(input.files[0]);
    }
  }

  handleFile(file: File): void {
    this.selectedFile = file;
    this.fileName = file.name;
    this.auditReport = null;
    this.lastError = '';
  }

  clearFile(): void {
    this.selectedFile = null;
    this.fileName = '';
    this.auditReport = null;
    this.lastError = '';
  }

  async runAudit(): Promise<void> {
    if (!this.selectedFile) {
      this.lastError = 'Veuillez sélectionner un fichier à analyser.';
      return;
    }

    this.analyzing = true;
    this.lastError = '';

    try {
      this.auditReport = await this.api.auditFiche(this.selectedFile);
      incrementStat('audits');
      addActivityEntry('🔍', 'Audit fiche');
    } catch (err: any) {
      console.error('Erreur audit:', err);
      this.lastError = err?.message || 'Erreur lors de l\'analyse de la fiche module.';
    } finally {
      this.analyzing = false;
    }
  }

  get filteredErrors(): AuditError[] {
    if (!this.auditReport) return [];
    return this.auditReport.errors.filter(err => {
      const matchSev = this.selectedSeverityFilter === 'ALL' || err.severity === this.selectedSeverityFilter;
      const matchCat = this.selectedCategoryFilter === 'ALL' || err.category === this.selectedCategoryFilter;
      return matchSev && matchCat;
    });
  }

  get categoriesList(): string[] {
    if (!this.auditReport) return [];
    const cats = new Set(this.auditReport.errors.map(e => e.category));
    return Array.from(cats);
  }

  getScoreColorClass(score: number): string {
    if (score >= 80) return 'score-high';
    if (score >= 60) return 'score-medium';
    return 'score-low';
  }
}
