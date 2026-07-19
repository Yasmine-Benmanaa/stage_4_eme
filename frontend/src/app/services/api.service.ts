import { Injectable } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class ApiService {
    async generate(files: File[]): Promise<any> {
        const form = new FormData();
        files.forEach(f => form.append('files', f));
        const res = await fetch('http://127.0.0.1:8001/generate', {
            method: 'POST',
            body: form
        });
        if (!res.ok) throw new Error('Failed');
        return res.json();
    }
}
