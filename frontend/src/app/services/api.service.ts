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

