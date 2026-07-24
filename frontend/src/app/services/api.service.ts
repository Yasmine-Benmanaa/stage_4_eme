import { Injectable } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class ApiService {
    async generateDownload(files: File[], subjectName: string = ''): Promise<Blob> {
        const form = new FormData();
        files.forEach(f => form.append('files', f));
        if (subjectName.trim()) {
            form.append('subject_name', subjectName.trim());
        }
        const res = await fetch('http://127.0.0.1:8000/generate-download', {
            method: 'POST',
            body: form
        });
        if (!res.ok) throw new Error('Failed to download ZIP');
        return await res.blob();
    }
    async translate(file: File): Promise<{ translated: string; isFiche: boolean }> {
        const form = new FormData();
        form.append('file', file);
        const res = await fetch('http://127.0.0.1:8000/translate', {
            method: 'POST',
            body: form
        });
        if (!res.ok) {
            const detail = await res.text();
            throw new Error(detail || 'Échec de la traduction');
        }
        const data = await res.json();
        return {
            translated: data.translated ?? '',
            isFiche: Boolean(data.is_fiche)
        };
    }

    async downloadTranslationPdf(text: string, filename: string = '', isFiche: boolean = false): Promise<Blob> {
        const form = new FormData();
        form.append('text', text);
        form.append('filename', filename);
        form.append('is_fiche', String(isFiche));
        const res = await fetch('http://127.0.0.1:8000/translate-download-pdf', {
            method: 'POST',
            body: form
        });
        if (!res.ok) {
            const detail = await res.text();
            throw new Error(detail || 'Échec du téléchargement PDF');
        }
        return await res.blob();
    }

    async downloadTranslationZip(text: string, filename: string = '', isFiche: boolean = false): Promise<Blob> {
        const form = new FormData();
        form.append('text', text);
        form.append('filename', filename);
        form.append('is_fiche', String(isFiche));
        const res = await fetch('http://127.0.0.1:8000/translate-download-zip', {
            method: 'POST',
            body: form
        });
        if (!res.ok) {
            const detail = await res.text();
            throw new Error(detail || 'Échec du téléchargement ZIP');
        }
        return await res.blob();
    }

    async generate(files: File[], subjectName: string = ''): Promise<any> {
        const form = new FormData();
        files.forEach(f => form.append('files', f));
        if (subjectName.trim()) {
            form.append('subject_name', subjectName.trim());
        }
        const res = await fetch('http://127.0.0.1:8000/generate', {
            method: 'POST',
            body: form
        });
        if (!res.ok) throw new Error('Failed');
        return await res.json();
    }
}

