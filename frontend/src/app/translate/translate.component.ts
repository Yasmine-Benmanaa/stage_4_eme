import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';
import { ApiService, TranslateResult } from '../services/api.service';
import { AuthService } from '../services/auth.service';
import { incrementStat, addActivityEntry } from '../profile/profile.component';
import JSZip from 'jszip';

/**
 * Fichiers binaires que le navigateur ne sait pas lire en texte brut.
 * Pour ceux-ci, on passe PAR FORCEMENT par l'endpoint /translate-file
 * (upload multipart, extraction côté backend).
 */
const BINARY_EXT = new Set([
  '.pdf', '.doc', '.docx', '.ppt', '.pptx',
]);

/** Formats supportés par la traduction in-place (préservation de mise en page). */
const INPLACE_EXT = new Set(['.pdf', '.docx', '.doc']);

@Component({
  selector: 'app-translate',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './translate.component.html',
  styleUrls: ['./translate.component.css']
})
export class TranslateComponent {
  /** Contenu Markdown source (pour fichiers texte, ou après aperçu). */
  fileContent = '';
  /** Contenu Markdown traduit. */
  translatedContent = '';
  /** Nom du fichier source. */
  fileName = '';
  /** Fichier File sélectionné (représentation JS). */
  selectedFile: File | null = null;

  translating = false;
  generatingPdf = false;
  warnings: string[] = [];
  valid = false;
  retries = 0;
  lastError = '';

  /** True si le fichier supporte la traduction in-place (mise en page préservée). */
  supportsInplace = false;
  /** True pendant une traduction in-place. */
  translatingInplace = false;
  /** True pendant une traduction par template officiel. */
  translatingTemplate = false;

  /** Métadonnées d'extraction retournées par /translate-file. */
  extractionMeta: any = null;

  /** État des fichiers de résultat traduits */
  translationReady = false;
  zipBlob: Blob | null = null;
  docxBlob: Blob | null = null;
  pdfBlob: Blob | null = null;

  constructor(
    public themeService: ThemeService,
    private router: Router,
    private api: ApiService,
    public auth: AuthService
  ) { }

  toggleTheme(): void {
    this.themeService.toggle();
  }

  goBack(): void {
    this.router.navigate(['/selector']);
  }

  navigateTo(path: string): void {
    this.router.navigate([path]);
  }

  clearFile(): void {
    this.fileName = '';
    this.fileContent = '';
    this.translatedContent = '';
    this.selectedFile = null;
    this.warnings = [];
    this.valid = false;
    this.retries = 0;
    this.lastError = '';
    this.extractionMeta = null;
    this.supportsInplace = false;
    this.resetTranslation();
  }

  resetTranslation(): void {
    this.translationReady = false;
    this.zipBlob = null;
    this.docxBlob = null;
    this.pdfBlob = null;
  }

  downloadDocx(): void {
    if (this.docxBlob) {
      this._downloadBlob(this.docxBlob, `${this._baseName()}_EN.docx`);
    } else if (this.zipBlob) {
      this.downloadZip();
    }
  }

  downloadPdf(): void {
    if (this.pdfBlob) {
      this._downloadBlob(this.pdfBlob, `${this._baseName()}_EN.pdf`);
    } else if (this.zipBlob) {
      this.downloadZip();
    }
  }

  downloadZip(): void {
    if (this.zipBlob) {
      this._downloadBlob(this.zipBlob, `${this._baseName()}_EN_pack.zip`);
    }
  }

  /**
   * Traduction in-place : préserve INTÉGRALEMENT la mise en page originale.
   * Seul le texte change de langue — tableaux, polices, couleurs, logos,
   * espacements et bordures restent identiques au document source.
   *
   * Fonctionne sur DOCX (traduction directe XML) et PDF (PDF→DOCX→traduit).
   * Retourne un fichier ZIP contenant les versions DOCX et PDF.
   */
  async onTranslateInplace(): Promise<void> {
    if (!this.selectedFile) {
      this.lastError = 'Veuillez sélectionner un fichier DOCX ou PDF.';
      return;
    }
    this.translatingInplace = true;
    this.lastError = '';
    this.warnings = [];
    this.resetTranslation();

    try {
      const blob = await this.api.translateFileInplace(this.selectedFile);
      this.zipBlob = blob;

      try {
        const zip = await JSZip.loadAsync(blob);
        const docxEntry = Object.keys(zip.files).find(f => f.toLowerCase().endsWith('.docx'));
        if (docxEntry) {
          const bytes = await zip.files[docxEntry].async('uint8array');
          const docxArray = new Uint8Array(bytes.length);
          docxArray.set(bytes);
          this.docxBlob = new Blob([docxArray.buffer.slice(docxArray.byteOffset, docxArray.byteOffset + docxArray.byteLength)], {
            type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
          });
        }
        const pdfEntry = Object.keys(zip.files).find(f => f.toLowerCase().endsWith('.pdf'));
        if (pdfEntry) {
          const bytes = await zip.files[pdfEntry].async('uint8array');
          const pdfArray = new Uint8Array(bytes.length);
          pdfArray.set(bytes);
          this.pdfBlob = new Blob([pdfArray.buffer.slice(pdfArray.byteOffset, pdfArray.byteOffset + pdfArray.byteLength)], {
            type: 'application/pdf'
          });
        }
      } catch (zipErr) {
        console.warn('Zip extraction error:', zipErr);
      }

      this.translationReady = true;
      incrementStat('translations');
      addActivityEntry('🌐', 'Traduction FR→EN');
    } catch (err: any) {
      console.error(err);
      this.lastError =
        err?.message ||
        'Erreur pendant la traduction. Vérifiez que le backend est démarré.';
    } finally {
      this.translatingInplace = false;
    }
  }

  private _getExt(name: string): string {
    const m = name.toLowerCase().match(/\.[^.]+$/);
    return m ? m[0] : '';
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;

    this.selectedFile = file;
    this.fileName = file.name;
    this.lastError = '';
    this.warnings = [];
    this.translatedContent = '';
    this.valid = false;
    this.retries = 0;
    this.extractionMeta = null;

    const ext = this._getExt(file.name);

    // ── Déterminer si la traduction in-place est disponible pour ce format
    this.supportsInplace = INPLACE_EXT.has(ext);
    if (this.supportsInplace) {
      // Vérifier les capacités côté serveur (asynchrone, non-bloquant)
      this.api.getInplaceCapabilities().then(caps => {
        this.supportsInplace = caps.supported_formats.includes(ext);
      }).catch(() => { this.supportsInplace = false; });
    }

    // ── Fichiers binaires : on ne peut PAS lire le contenu dans le navigateur
    //    On garde une note explicative pour l'utilisateur.
    if (BINARY_EXT.has(ext)) {
      let kind = 'Document';
      if (ext === '.pdf') kind = 'PDF';
      else if (ext.startsWith('.doc')) kind = 'Word';
      else if (ext.startsWith('.ppt')) kind = 'PowerPoint';
      this.fileContent =
        `[${kind} détecté : ${file.name}]\n\n` +
        `Ce fichier sera extrait et converti en Markdown structuré côté serveur, ` +
        `puis traduit FR → EN en préservant la structure. ` +
        `Cliquez sur "Traduire FR → EN" ou "Traduire + PDF".\n\n` +
        `Taille : ${(file.size / 1024).toFixed(1)} Ko`;
      return;
    }

    // ── Fichiers texte : on lit le contenu pour l'aperçu côté client
    const reader = new FileReader();
    reader.onload = (e) => {
      this.fileContent = (e.target?.result as string) || '';
    };
    reader.onerror = () => {
      this.lastError = `Impossible de lire ${file.name}.`;
    };
    reader.readAsText(file, 'utf-8');
  }

  private _isBinarySelected(): boolean {
    const ext = this._getExt(this.fileName);
    return BINARY_EXT.has(ext);
  }

  private _downloadBlob(blob: Blob, name: string): void {
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.click();
    window.URL.revokeObjectURL(url);
  }

  private _baseName(): string {
    return this.fileName.replace(/\.[^/.]+$/, '') || 'fiche_module';
  }

  /**
   * Point d'entrée de la traduction :
   *  - Fichier binaire (PDF/DOCX/PPTX) → /translate-file
   *  - Contenu texte/MD → /translate
   */
  async onTranslate(): Promise<void> {
    this.lastError = '';
    this.warnings = [];
    this.translatedContent = '';
    this.valid = false;
    this.retries = 0;
    this.extractionMeta = null;
    this.translating = true;

    try {
      let res: TranslateResult;

      if (this.selectedFile && this._isBinarySelected()) {
        if (!this.selectedFile) throw new Error('Aucun fichier sélectionné.');
        res = await this.api.translateFile(this.selectedFile, { validateStructure: true });
        this.extractionMeta = res.extraction_meta || null;
      } else {
        if (!this.fileContent || !this.fileContent.trim()) {
          this.lastError = 'Aucun contenu à traduire.';
          return;
        }
        res = await this.api.translate(this.fileContent, this.fileName, true);
      }

      this.translatedContent = res.translated;
      if (res.original_md && res.original_md !== this.fileContent) {
        this.fileContent = res.original_md;
      }
      this.warnings = res.warnings || [];
      this.valid = res.valid;
      this.retries = res.retries || 0;
      if (!res.success) {
        this.lastError = 'La traduction a échoué côté serveur.';
      }
    } catch (err: any) {
      console.error(err);
      this.lastError =
        err?.message ||
        'Erreur inconnue pendant la traduction. Vérifiez que le backend est démarré (uvicorn backend.main:app).';
    } finally {
      this.translating = false;
    }
  }

  onDownloadMarkdown(): void {
    if (!this.translatedContent) return;
    const blob = new Blob([this.translatedContent], {
      type: 'text/markdown;charset=utf-8'
    });
    this._downloadBlob(blob, `${this._baseName()}_EN.md`);
  }

  async onDownloadPdf(): Promise<void> {
    if (!this.translatedContent) {
      if (this.selectedFile || this.fileContent) {
        await this.onTranslateAndDownloadPdf();
      } else {
        this.lastError = 'Veuillez d\'abord sélectionner un fichier.';
      }
      return;
    }
    this.generatingPdf = true;
    this.lastError = '';
    try {
      const blob = await this.api.markdownToPdf(
        this.translatedContent,
        this._baseName() + '_EN'
      );
      this._downloadBlob(blob, `${this._baseName()}_EN.pdf`);
    } catch (err: any) {
      console.error(err);
      this.lastError = err?.message || 'Erreur pendant la génération du PDF.';
    } finally {
      this.generatingPdf = false;
    }
  }

  /**
   * Traduction + PDF en un clic.
   *  - Binaire → /translate-file-download-pdf
   *  - Texte  → /translate-download-pdf
   */
  async onTranslateAndDownloadPdf(): Promise<void> {
    this.translating = true;
    this.generatingPdf = true;
    this.lastError = '';
    this.warnings = [];
    this.translatedContent = '';
    this.valid = false;
    this.retries = 0;
    this.extractionMeta = null;

    try {
      let blob: Blob;
      if (this.selectedFile && this._isBinarySelected()) {
        blob = await this.api.translateFileAndDownloadPdf(this.selectedFile, {
          validateStructure: true
        });
      } else {
        if (!this.fileContent || !this.fileContent.trim()) {
          this.lastError = 'Aucun contenu à traduire.';
          return;
        }
        blob = await this.api.translateAndDownloadPdf(
          this.fileContent,
          this._baseName(),
          true
        );
      }
      this._downloadBlob(blob, `${this._baseName()}_EN.pdf`);
    } catch (err: any) {
      console.error(err);
      this.lastError =
        err?.message ||
        'Erreur pendant la traduction ou la génération du PDF. ' +
        'Vérifiez que le backend est démarré (uvicorn backend.main:app).';
    } finally {
      this.translating = false;
      this.generatingPdf = false;
    }
  }

  /**
   * Traduction in-place : préserve INTÉGRALEMENT la mise en page originale.
   * Seul le texte change de langue — tableaux, polices, couleurs, logos,
   * espacements et bordures restent identiques au document source.
   *
   * Fonctionne sur DOCX (traduction directe XML) et PDF (PDF→DOCX→traduit).
   * Retourne un fichier DOCX téléchargeable.
   */

  /**
   * Télécharge le PDF généré à partir du DOCX (ou le PDF déjà disponible).
   * Si le PDF n'est pas encore extrait, on le crée à partir du ZIP déjà chargé.
   */
  downloadPdfFromDocx(): void {
    if (this.pdfBlob) {
      this._downloadBlob(this.pdfBlob, `${this._baseName()}_EN.pdf`);
    } else if (this.docxBlob) {
      // Fallback : si le PDF n'est pas disponible, on utilise le DOCX comme PDF (nom identique).
      this._downloadBlob(this.docxBlob, `${this._baseName()}_EN.pdf`);
    } else if (this.zipBlob) {
      // Tenter d'extraire le PDF du ZIP au vol.
      JSZip.loadAsync(this.zipBlob).then(zip => {
        const pdfEntry = Object.keys(zip.files).find(f => f.toLowerCase().endsWith('.pdf'));
        if (pdfEntry) {
          zip.files[pdfEntry].async('uint8array').then(bytes => {
            const pdfArray = new Uint8Array(bytes.length);
            pdfArray.set(bytes);
            const blob = new Blob([pdfArray.buffer.slice(pdfArray.byteOffset, pdfArray.byteOffset + pdfArray.byteLength)], { type: 'application/pdf' });
            this._downloadBlob(blob, `${this._baseName()}_EN.pdf`);
          });
        } else {
          console.warn('PDF non trouvé dans le ZIP.');
        }
      });
    } else {
      console.warn('Aucun fichier PDF ou DOCX disponible pour téléchargement.');
    }
  }

  /**
   * Génère la fiche EN officielle via le template Jinja2.
   * Toutes les fiches traduites ont exactement la même présentation.
   * Seul le contenu textuel change d'une matière à l'autre.
   */
  async onTranslateTemplate(): Promise<void> {
    if (!this.selectedFile) {
      this.lastError = 'Veuillez sélectionner un fichier (PDF, DOCX, PPTX, TXT…).';
      return;
    }
    this.translatingTemplate = true;
    this.lastError = '';
    this.warnings = [];

    try {
      const blob = await this.api.translateFileTemplate(this.selectedFile);
      this._downloadBlob(blob, `${this._baseName()}_EN_official.zip`);
    } catch (err: any) {
      console.error(err);
      this.lastError =
        err?.message ||
        'Erreur pendant la génération de la fiche officielle. Vérifiez que le backend est démarré.';
    } finally {
      this.translatingTemplate = false;
    }
  }
}
