import { Injectable } from '@angular/core';

export interface TranslateResult {
    success: boolean;
    translated: string;
    original_md?: string;
    warnings: string[];
    retries: number;
    valid: boolean;
    filename?: string;
    extraction_meta?: {
        filename: string;
        extension: string;
        chars_raw: number;
        chars_md: number;
        headings_count: number;
        has_structure: boolean;
    };
}

export interface TranslateFileOptions {
    validateStructure?: boolean;
    model?: string;
}

export interface AuditError {
    category: string;
    severity: 'LOW' | 'MEDIUM' | 'HIGH';
    location: string;
    problem: string;
    recommendation: string;
}

export interface AuditReport {
    global_score: number;
    structure_score: number;
    learning_objectives_score: number;
    bloom_score: number;
    pedagogical_coherence_score: number;
    language_score: number;
    completeness_score: number;
    errors_count: number;
    high_severity_count: number;
    medium_severity_count: number;
    low_severity_count: number;
    errors: AuditError[];
    recommendations: string[];
    execution_metrics?: any;
}

export interface CriteriaScore {
    mistral: number;
    qwen: number;
}

export interface SupportFileDetail {
    source: string;
    chars: number;
    status: 'OK' | 'ECHEC_VIDE' | 'SUSPECT_TROP_COURT';
}

export interface SupportExtractionDiagnostic {
    files_provided: number;
    files_extracted_ok: number;
    files_suspect: number;
    total_chars: number;
    per_file_details: SupportFileDetail[];
}

export interface ModelComparisonReport {
    recommended_model: string;
    score_difference: number;
    explanation: string;
    fidelity_warning: string | null;
    support_extraction_diagnostic: SupportExtractionDiagnostic;
    comparison_table: {
        fidelity_score: CriteriaScore;
        word_overlap_ratio_percent: CriteriaScore;
        structure_score: CriteriaScore;
        learning_objectives_score: CriteriaScore;
        bloom_score: CriteriaScore;
        pedagogical_coherence_score: CriteriaScore;
        language_score: CriteriaScore;
        final_quality_score: CriteriaScore;
    };
    bloom_section: {
        mistral: { bloom_score: number; incoherent_count: number; total_bloom_flags: number };
        qwen: { bloom_score: number; incoherent_count: number; total_bloom_flags: number };
    };
    execution_times_indicative: {
        mistral_time_ms?: number;
        qwen_time_ms?: number;
        unit: string;
        note: string;
    };
    details: {
        mistral: AuditReport;
        qwen: AuditReport;
    };
}

export interface BatchComparisonReport {
    total_subjects_compared: number;
    overall_recommended_model: string;
    aggregated_summary: {
        avg_global_quality_score: CriteriaScore;
        avg_bloom_score: CriteriaScore;
        win_distribution: Record<string, number>;
    };
    subject_results: (ModelComparisonReport & { subject: string })[];
}

@Injectable({ providedIn: 'root' })
export class ApiService {
    private readonly baseUrl = 'http://127.0.0.1:8000';

    async generateDownload(files: File[], subjectName: string = ''): Promise<Blob> {
        const form = new FormData();
        files.forEach(f => form.append('files', f));
        if (subjectName.trim()) {
            form.append('subject_name', subjectName.trim());
        }
        const res = await fetch(`${this.baseUrl}/generate-download`, {
            method: 'POST',
            body: form
        });
        if (!res.ok) throw new Error('Failed to download ZIP');
        return await res.blob();
    }

    async generate(files: File[], subjectName: string = ''): Promise<any> {
        const form = new FormData();
        files.forEach(f => form.append('files', f));
        if (subjectName.trim()) {
            form.append('subject_name', subjectName.trim());
        }
        const res = await fetch(`${this.baseUrl}/generate`, {
            method: 'POST',
            body: form
        });
        if (!res.ok) throw new Error('Failed');
        return await res.json();
    }

    // ═══════════════════════════════════════════════════════════════════════
    // ENDPOINTS TRADUCTION
    // ═══════════════════════════════════════════════════════════════════════

    /**
     * Traduit un contenu Markdown pédagogique FR → EN via Ollama.
     * Préserve la structure, les verbes de Bloom, les codes AA/INF/etc.
     */
    async translate(
        content: string,
        filename: string = '',
        validateStructure: boolean = true
    ): Promise<TranslateResult> {
        const res = await fetch(`${this.baseUrl}/translate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                content,
                filename,
                validate_structure: validateStructure
            })
        });
        if (!res.ok) {
            const text = await res.text();
            throw new Error(`Translation failed (${res.status}): ${text}`);
        }
        return await res.json();
    }

    /**
     * Traduit + génère un PDF téléchargeable en une seule requête.
     */
    async translateAndDownloadPdf(
        content: string,
        filename: string = 'fiche_module',
        validateStructure: boolean = true
    ): Promise<Blob> {
        const res = await fetch(`${this.baseUrl}/translate-download-pdf`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                content,
                filename,
                validate_structure: validateStructure
            })
        });
        if (!res.ok) {
            const text = await res.text();
            throw new Error(`Translate + PDF failed (${res.status}): ${text}`);
        }
        return await res.blob();
    }

    /**
     * Convertit un Markdown (déjà traduit ou non) en PDF téléchargeable,
     * sans effectuer de nouvelle traduction.
     */
    async markdownToPdf(content: string, filename: string = 'document'): Promise<Blob> {
        const res = await fetch(`${this.baseUrl}/markdown-to-pdf`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content, filename })
        });
        if (!res.ok) {
            const text = await res.text();
            throw new Error(`Markdown → PDF failed (${res.status}): ${text}`);
        }
        return await res.blob();
    }

    // ═══════════════════════════════════════════════════════════════════════
    // ENDPOINTS UPLOAD DE FICHIER (PDF / DOCX / PPTX / etc.)
    // ═══════════════════════════════════════════════════════════════════════

    private _buildFileFormData(file: File, options?: TranslateFileOptions): FormData {
        const form = new FormData();
        form.append('file', file);
        if (options?.model) form.append('model', options.model);
        form.append(
            'validate_structure',
            options?.validateStructure === false ? 'false' : 'true'
        );
        return form;
    }

    /**
     * Upload un fichier pédagogique (PDF, DOCX, DOC, PPTX, PPT, TXT, MD)
     * -> Extrait le texte -> Convertit en Markdown structuré -> Traduit FR→EN.
     */
    async translateFile(
        file: File,
        options?: TranslateFileOptions
    ): Promise<TranslateResult> {
        const res = await fetch(`${this.baseUrl}/translate-file`, {
            method: 'POST',
            body: this._buildFileFormData(file, options)
        });
        if (!res.ok) {
            const text = await res.text();
            throw new Error(`Translate file failed (${res.status}): ${text}`);
        }
        return await res.json();
    }

    /**
     * Upload fichier → traduction → PDF EN, directement en téléchargement binaire.
     */
    async translateFileAndDownloadPdf(
        file: File,
        options?: TranslateFileOptions
    ): Promise<Blob> {
        const res = await fetch(`${this.baseUrl}/translate-file-download-pdf`, {
            method: 'POST',
            body: this._buildFileFormData(file, options)
        });
        if (!res.ok) {
            const text = await res.text();
            throw new Error(`Translate file → PDF failed (${res.status}): ${text}`);
        }
        return await res.blob();
    }

    // ═══════════════════════════════════════════════════════════════════════
    // TRADUCTION AVEC PRÉSERVATION DE MISE EN PAGE (in-place)
    // ═══════════════════════════════════════════════════════════════════════

    /**
     * Vérifie les capacités in-place disponibles côté serveur.
     */
    async getInplaceCapabilities(): Promise<{
        docx_inplace: boolean;
        pdf_inplace: boolean;
        supported_formats: string[];
    }> {
        const res = await fetch(`${this.baseUrl}/translate-inplace-available`);
        if (!res.ok) return { docx_inplace: false, pdf_inplace: false, supported_formats: [] };
        return await res.json();
    }

    /**
     * Traduit un fichier DOCX ou PDF FR → EN en préservant INTÉGRALEMENT
     * la mise en page originale (tableaux, polices, couleurs, logos, etc.).
     *
     * - DOCX : traduction directe sur le XML des runs.
     * - PDF  : conversion PDF → DOCX via pdf2docx, puis traduction in-place.
     *
     * Retourne un Blob DOCX téléchargeable, visuellement identique à l'original.
     */
    async translateFileInplace(file: File): Promise<Blob> {
        const form = new FormData();
        form.append('file', file);
        const res = await fetch(`${this.baseUrl}/translate-file-inplace`, {
            method: 'POST',
            body: form,
        });
        if (!res.ok) {
            const text = await res.text();
            throw new Error(`Traduction in-place échouée (${res.status}): ${text}`);
        }
        return await res.blob();
    }

    // ═══════════════════════════════════════════════════════════════════════
    // TRADUCTION AVEC TEMPLATE OFFICIEL ANGLAIS
    // ═══════════════════════════════════════════════════════════════════════

    /**
     * Traduit une fiche module FR → EN en utilisant le template HTML officiel.
     *
     * Pipeline côté serveur :
     *   Extraction texte → Parsing structuré → Traduction LLM → Template Jinja2 → PDF + DOCX
     *
     * Toutes les fiches traduites ont exactement la même présentation.
     * Seul le contenu textuel change d'une matière à l'autre.
     *
     * Retourne un Blob ZIP contenant le PDF et le DOCX.
     */
    async translateFileTemplate(file: File): Promise<Blob> {
        const form = new FormData();
        form.append('file', file);
        const res = await fetch(`${this.baseUrl}/translate-file-template`, {
            method: 'POST',
            body: form,
        });
        if (!res.ok) {
            const errText = await res.text();
            let detail = errText;
            try {
                const j = JSON.parse(errText);
                detail = j.detail || errText;
            } catch { /* ignore */ }
            throw new Error(`Génération fiche EN échouée (${res.status}): ${detail}`);
        }
        return await res.blob();
    }

    // ═══════════════════════════════════════════════════════════════════════
    // ENDPOINTS MODULE 1 (AUDIT FICHE) & MODULE 2 (COMPARAISON MODÈLES)
    // ═══════════════════════════════════════════════════════════════════════

    /**
     * Module 1 : Effectue l'audit automatique d'une fiche module importée.
     */
    async auditFiche(file: File): Promise<AuditReport> {
        const form = new FormData();
        form.append('file', file);
        const res = await fetch(`${this.baseUrl}/api/audit-fiche`, {
            method: 'POST',
            body: form
        });
        if (!res.ok) {
            const errText = await res.text();
            throw new Error(`Audit échoué (${res.status}): ${errText}`);
        }
        return await res.json();
    }

    /**
     * Module 2 : Compare deux fiches générées par Mistral et Qwen2.5 (mode simple).
     */
    async compareModels(
        mistralFile: File,
        qwenFile: File,
        courseSupports?: File[],
        mistralTimeMs?: number,
        qwenTimeMs?: number
    ): Promise<ModelComparisonReport> {
        const form = new FormData();
        form.append('mistral_file', mistralFile);
        form.append('qwen_file', qwenFile);
        if (courseSupports && courseSupports.length) {
            courseSupports.forEach(cs => form.append('course_supports', cs));
        }
        if (mistralTimeMs !== undefined) form.append('mistral_time_ms', mistralTimeMs.toString());
        if (qwenTimeMs !== undefined) form.append('qwen_time_ms', qwenTimeMs.toString());

        const res = await fetch(`${this.baseUrl}/api/compare-models`, {
            method: 'POST',
            body: form
        });
        if (!res.ok) {
            const errText = await res.text();
            throw new Error(`Comparaison des modèles échouée (${res.status}): ${errText}`);
        }
        return await res.json();
    }

    /**
     * Module 2 : Comparaison batch sur plusieurs fichiers de matières.
     */
    async compareModelsBatch(files: File[]): Promise<BatchComparisonReport> {
        const form = new FormData();
        files.forEach(f => form.append('files', f));
        const res = await fetch(`${this.baseUrl}/api/compare-models/batch`, {
            method: 'POST',
            body: form
        });
        if (!res.ok) {
            const errText = await res.text();
            throw new Error(`Comparaison batch échouée (${res.status}): ${errText}`);
        }
        return await res.json();
    }
}
