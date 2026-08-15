import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';
import { ApiService, ModelComparisonReport, BatchComparisonReport } from '../services/api.service';
import { AuthService } from '../services/auth.service';
import { incrementStat, addActivityEntry } from '../profile/profile.component';

@Component({
  selector: 'app-comparison',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './compare.component.html',
  styleUrls: ['./compare.component.css']
})
export class ComparisonComponent {
  mode: 'SINGLE' | 'BATCH' = 'SINGLE';

  // Mode Single
  mistralFile: File | null = null;
  qwenFile: File | null = null;
  courseSupportFiles: File[] = [];

  // Mode Batch
  batchFiles: File[] = [];

  comparing = false;
  lastError = '';

  singleReport: ModelComparisonReport | null = null;
  batchReport: BatchComparisonReport | null = null;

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

  setMode(mode: 'SINGLE' | 'BATCH'): void {
    this.mode = mode;
    this.lastError = '';
  }

  onMistralSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files[0]) {
      this.mistralFile = input.files[0];
    }
  }

  onQwenSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files[0]) {
      this.qwenFile = input.files[0];
    }
  }

  onSupportSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files.length) {
      this.courseSupportFiles = Array.from(input.files);
    }
  }

  onBatchFilesSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files) {
      this.batchFiles = Array.from(input.files);
    }
  }

  clearSingleFiles(): void {
    this.mistralFile = null;
    this.qwenFile = null;
    this.courseSupportFiles = [];
    this.singleReport = null;
    this.lastError = '';
  }

  clearBatchFiles(): void {
    this.batchFiles = [];
    this.batchReport = null;
    this.lastError = '';
  }

  async runComparison(): Promise<void> {
    this.lastError = '';

    if (this.mode === 'SINGLE') {
      if (!this.mistralFile || !this.qwenFile) {
        this.lastError = 'Veuillez sélectionner à la fois la fiche Mistral et la fiche Qwen.';
        return;
      }

      this.comparing = true;
      try {
        this.singleReport = await this.api.compareModels(
          this.mistralFile,
          this.qwenFile,
          this.courseSupportFiles.length ? this.courseSupportFiles : undefined
        );
        incrementStat('comparisons');
        addActivityEntry('⚖️', 'Comparaison Mistral vs Qwen');
      } catch (err: any) {
        console.error('Erreur comparaison:', err);
        this.lastError = err?.message || 'Erreur lors de la comparaison des modèles.';
      } finally {
        this.comparing = false;
      }
    } else {
      if (!this.batchFiles || this.batchFiles.length < 2) {
        this.lastError = 'Veuillez sélectionner au moins 2 fichiers (fiches Mistral et Qwen de plusieurs matières).';
        return;
      }

      this.comparing = true;
      try {
        this.batchReport = await this.api.compareModelsBatch(this.batchFiles);
        incrementStat('comparisons');
        addActivityEntry('⚖️', 'Comparaison batch');
      } catch (err: any) {
        console.error('Erreur comparaison batch:', err);
        this.lastError = err?.message || 'Erreur lors de la comparaison batch.';
      } finally {
        this.comparing = false;
      }
    }
  }

  getScoreColorClass(score: number): string {
    if (score >= 80) return 'score-high';
    if (score >= 65) return 'score-medium';
    return 'score-low';
  }
}
