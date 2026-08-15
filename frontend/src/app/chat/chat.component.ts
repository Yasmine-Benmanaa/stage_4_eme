import { Component, OnInit, OnDestroy, ViewChild, ElementRef, AfterViewChecked } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';
import { AuthService } from '../services/auth.service';

// ─── Types ──────────────────────────────────────────────────────────────────

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources?: string[];
  timestamp: Date;
  streaming?: boolean;
}

interface UploadedFile {
  name: string;
  size: number;
  chunks?: number;
  status: 'pending' | 'uploading' | 'ok' | 'error';
  error?: string;
}

interface PredefinedQuestion {
  fr: string;
  en: string;
}

interface PredefinedQuestions {
  structure: PredefinedQuestion[];
  bloom: PredefinedQuestion[];
  content: PredefinedQuestion[];
}

// ─── Component ───────────────────────────────────────────────────────────────

@Component({
  selector: 'app-chat',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './chat.component.html',
  styleUrls: ['./chat.component.css']
})
export class ChatComponent implements OnInit, OnDestroy, AfterViewChecked {

  @ViewChild('messagesEnd') private messagesEnd!: ElementRef;
  @ViewChild('fileInput') private fileInput!: ElementRef<HTMLInputElement>;

  private readonly BASE_URL = 'http://127.0.0.1:8000';

  // ── State ─────────────────────────────────────────────────────────────────
  sessionId: string | null = null;
  messages: ChatMessage[] = [];
  question = '';
  isLoading = false;
  isDragOver = false;
  uploadedFiles: UploadedFile[] = [];
  isUploading = false;
  uploadError = '';
  uiLang: 'fr' | 'en' = 'fr';
  predefinedQuestions: PredefinedQuestions | null = null;
  private shouldScrollBottom = false;
  private _eventSource: EventSource | null = null;

  // ── Categories label map ──────────────────────────────────────────────────
  readonly categoryLabels: Record<string, { fr: string; en: string; icon: string }> = {
    structure: { fr: 'Structure de la fiche', en: 'Module sheet structure', icon: '📋' },
    bloom: { fr: 'Taxonomie de Bloom', en: "Bloom's taxonomy", icon: '🌺' },
    content: { fr: 'Contenu du cours', en: 'Course content', icon: '📚' },
  };

  constructor(
    public themeService: ThemeService,
    private router: Router,
    public auth: AuthService
  ) { }

  ngOnInit(): void {
    this.loadPredefinedQuestions();
    this.showWelcome();
  }

  ngOnDestroy(): void {
    this._eventSource?.close();
  }

  ngAfterViewChecked(): void {
    if (this.shouldScrollBottom) {
      this.scrollToBottom();
      this.shouldScrollBottom = false;
    }
  }

  // ── Navigation ────────────────────────────────────────────────────────────

  navigateTo(path: string): void {
    this.router.navigate([path]);
  }

  toggleTheme(): void {
    this.themeService.toggle();
  }

  toggleLang(): void {
    this.uiLang = this.uiLang === 'fr' ? 'en' : 'fr';
  }

  // ── Predefined questions ──────────────────────────────────────────────────

  async loadPredefinedQuestions(): Promise<void> {
    try {
      const res = await fetch(`${this.BASE_URL}/api/rag/questions`);
      if (res.ok) {
        const data = await res.json();
        this.predefinedQuestions = data.questions;
      }
    } catch {
      // Fallback inline si le backend n'est pas dispo
      this.predefinedQuestions = {
        structure: [
          { fr: "Quels sont les acquis d'apprentissage (AA) de ce module ?", en: "What are the learning outcomes (LOs) of this module?" },
          { fr: "Quel est l'objectif général du module ?", en: "What is the overall objective of this module?" },
          { fr: "Quelle est la méthode d'évaluation utilisée ?", en: "What assessment method is used?" },
          { fr: "Quels sont les prérequis du module ?", en: "What are the prerequisites for this module?" },
          { fr: "Quel est le volume horaire du module (HE, HNE, ECTS) ?", en: "What is the course workload (HE, HNE, ECTS)?" },
          { fr: "Quelles sont les références bibliographiques ?", en: "What are the bibliographic references?" },
        ],
        bloom: [
          { fr: "Quel est le niveau Bloom le plus élevé atteint dans ce module ?", en: "What is the highest Bloom level reached in this module?" },
          { fr: "Combien d'acquis sont au niveau Créer (niveau 6) ?", en: "How many learning outcomes are at the Create level (level 6)?" },
          { fr: "La progression des niveaux Bloom est-elle cohérente ?", en: "Is the progression of Bloom levels coherent?" },
          { fr: "Quels verbes d'action Bloom sont utilisés dans les AA ?", en: "What Bloom action verbs are used in the learning outcomes?" },
        ],
        content: [
          { fr: "Combien de chapitres/séances contient ce cours ?", en: "How many chapters/sessions does this course contain?" },
          { fr: "Quels sont les thèmes principaux abordés dans ce module ?", en: "What are the main topics covered in this module?" },
          { fr: "Quelle séance traite de quel sujet ?", en: "Which session covers which subject?" },
          { fr: "Y a-t-il des travaux pratiques prévus dans ce module ?", en: "Are there any practical sessions (lab work) planned?" },
          { fr: "Qui est le responsable de ce module ?", en: "Who is the coordinator of this module?" },
        ],
      };
    }
  }

  getCategoryKeys(): string[] {
    return this.predefinedQuestions ? Object.keys(this.predefinedQuestions) : [];
  }

  getQuestionsForCategory(cat: string): PredefinedQuestion[] {
    return (this.predefinedQuestions as any)?.[cat] ?? [];
  }

  clickPredefined(q: PredefinedQuestion): void {
    this.question = this.uiLang === 'fr' ? q.fr : q.en;
    this.sendMessage();
  }

  // ── File upload ───────────────────────────────────────────────────────────

  onDragOver(e: DragEvent): void {
    e.preventDefault();
    this.isDragOver = true;
  }

  onDragLeave(e: DragEvent): void {
    e.preventDefault();
    this.isDragOver = false;
  }

  onDrop(e: DragEvent): void {
    e.preventDefault();
    this.isDragOver = false;
    const files = Array.from(e.dataTransfer?.files ?? []);
    if (files.length) this.uploadFiles(files);
  }

  onFileSelected(e: Event): void {
    const input = e.target as HTMLInputElement;
    if (input.files?.length) {
      this.uploadFiles(Array.from(input.files));
      input.value = '';
    }
  }

  triggerFileInput(): void {
    this.fileInput.nativeElement.click();
  }

  async uploadFiles(files: File[]): Promise<void> {
    if (!files.length) return;
    this.isUploading = true;
    this.uploadError = '';

    // Ajouter les fichiers en état pending
    const newEntries: UploadedFile[] = files.map(f => ({
      name: f.name,
      size: f.size,
      status: 'uploading',
    }));
    this.uploadedFiles.push(...newEntries);

    const form = new FormData();
    files.forEach(f => form.append('files', f));
    if (this.sessionId) form.append('session_id', this.sessionId);

    try {
      const res = await fetch(`${this.BASE_URL}/api/rag/upload`, {
        method: 'POST',
        body: form,
      });

      if (!res.ok) {
        const errText = await res.text();
        throw new Error(`Upload failed (${res.status}): ${errText}`);
      }

      const data = await res.json();
      this.sessionId = data.session_id;

      // Mettre à jour les statuts
      for (const entry of newEntries) {
        const result = data.results?.find((r: any) => r.filename === entry.name);
        const error = data.errors?.find((e: any) => e.filename === entry.name);
        if (result) {
          entry.status = 'ok';
          entry.chunks = result.chunks;
        } else if (error) {
          entry.status = 'error';
          entry.error = error.error;
        } else {
          entry.status = 'ok';
        }
      }

      // Message système
      const count = data.files_processed ?? files.length;
      const names = files.map(f => f.name).join(', ');
      this.addSystemMessage(
        this.uiLang === 'fr'
          ? `✅ ${count} fichier(s) chargé(s) : ${names}`
          : `✅ ${count} file(s) loaded: ${names}`
      );

    } catch (err: any) {
      this.uploadError = err.message ?? 'Upload error';
      for (const entry of newEntries) {
        entry.status = 'error';
        entry.error = this.uploadError;
      }
    } finally {
      this.isUploading = false;
    }
  }

  removeFile(idx: number): void {
    this.uploadedFiles.splice(idx, 1);
  }

  clearSession(): void {
    if (this.sessionId) {
      fetch(`${this.BASE_URL}/api/rag/session/${this.sessionId}`, { method: 'DELETE' })
        .catch(() => { });
    }
    this.sessionId = null;
    this.uploadedFiles = [];
    this.messages = [];
    this.uploadError = '';
    this.showWelcome();
  }

  // ── Chat ──────────────────────────────────────────────────────────────────

  async sendMessage(): Promise<void> {
    const q = this.question.trim();
    if (!q || this.isLoading) return;

    const okFiles = this.uploadedFiles.filter(f => f.status === 'ok');
    if (!this.sessionId || okFiles.length === 0) {
      this.addSystemMessage(
        this.uiLang === 'fr'
          ? '⚠️ Veuillez d\'abord uploader vos fichiers (fiches modules ou cours) dans le panneau de gauche.'
          : '⚠️ Please upload your files first (module sheets or course materials) in the left panel.'
      );
      return;
    }

    this.question = '';
    this.addMessage('user', q);
    this.isLoading = true;

    // Créer le message assistant avec streaming
    const assistantMsg = this.addMessage('assistant', '', [], true);

    try {
      const res = await fetch(`${this.BASE_URL}/api/rag/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: this.sessionId,
          question: q,
          stream: true,
        }),
      });

      if (!res.ok) {
        // Lire le message d'erreur détaillé du serveur
        let detail = `HTTP ${res.status}`;
        try {
          const errJson = await res.json();
          detail = errJson.detail ?? detail;
        } catch {
          try { detail = await res.text() || detail; } catch { /* ignore */ }
        }

        // 404 = session expirée (backend redémarré) → guider l'utilisateur
        if (res.status === 404) {
          this.sessionId = null;
          this.uploadedFiles = [];
          assistantMsg.content = this.uiLang === 'fr'
            ? '⚠️ La session a expiré (le serveur a été redémarré). Veuillez re-uploader vos fichiers.'
            : '⚠️ Session expired (server was restarted). Please re-upload your files.';
        } else {
          assistantMsg.content = this.uiLang === 'fr'
            ? `❌ Erreur serveur (${res.status}) : ${detail}`
            : `❌ Server error (${res.status}): ${detail}`;
        }
        assistantMsg.streaming = false;
        return;
      }

      if (!res.body) {
        throw new Error('No response body');
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          const token = line.slice(6);
          if (token === '[DONE]') break;
          if (token.startsWith('[ERROR]')) {
            assistantMsg.content += `\n⚠️ ${token.slice(7)}`;
            break;
          }
          // Restaurer les sauts de ligne encodés
          assistantMsg.content += token.replace(/\\n/g, '\n');
          this.shouldScrollBottom = true;
        }
      }

      assistantMsg.streaming = false;

    } catch (err: any) {
      assistantMsg.content =
        this.uiLang === 'fr'
          ? `❌ Erreur : ${err.message}`
          : `❌ Error: ${err.message}`;
      assistantMsg.streaming = false;
    } finally {
      this.isLoading = false;
      this.shouldScrollBottom = true;
    }
  }

  onKeydown(e: KeyboardEvent): void {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      this.sendMessage();
    }
  }

  clearChat(): void {
    this.messages = [];
    this.showWelcome();
  }

  // ── Helpers ───────────────────────────────────────────────────────────────

  private addMessage(
    role: 'user' | 'assistant',
    content: string,
    sources: string[] = [],
    streaming = false
  ): ChatMessage {
    const msg: ChatMessage = {
      id: crypto.randomUUID(),
      role,
      content,
      sources,
      timestamp: new Date(),
      streaming,
    };
    this.messages.push(msg);
    this.shouldScrollBottom = true;
    return msg;
  }

  private addSystemMessage(text: string): void {
    this.addMessage('assistant', text);
  }

  private showWelcome(): void {
    const welcome: ChatMessage = {
      id: 'welcome',
      role: 'assistant',
      content:
        this.uiLang === 'fr'
          ? '👋 Bonjour ! Je suis votre assistant pédagogique. Uploadez vos fiches modules et supports de cours, puis posez-moi vos questions. Toutes mes réponses sont basées **uniquement** sur les fichiers que vous avez chargés.'
          : '👋 Hello! I am your pedagogical assistant. Upload your module sheets and course materials, then ask me anything. All my answers are based **only** on the files you have loaded.',
      timestamp: new Date(),
    };
    this.messages = [welcome];
  }

  private scrollToBottom(): void {
    try {
      this.messagesEnd?.nativeElement?.scrollIntoView({ behavior: 'smooth' });
    } catch { /* ignore */ }
  }

  formatSize(bytes: number): string {
    if (bytes < 1024) return `${bytes} o`;
    if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} Ko`;
    return `${(bytes / 1048576).toFixed(1)} Mo`;
  }

  formatTime(d: Date): string {
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  // Converts \n in content to <br> for display — used with [innerHTML]
  formatContent(text: string): string {
    return text
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.*?)\*/g, '<em>$1</em>')
      .replace(/`(.*?)`/g, '<code>$1</code>')
      .replace(/\n/g, '<br>');
  }

  get hasReadyFiles(): boolean {
    return this.uploadedFiles.some(f => f.status === 'ok');
  }
}
