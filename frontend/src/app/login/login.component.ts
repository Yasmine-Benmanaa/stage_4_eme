import { Component } from '@angular/core';
import { Router } from '@angular/router';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ThemeService } from '../services/theme.service';

@Component({
    selector: 'app-login',
    standalone: true,
    imports: [CommonModule, FormsModule],
    templateUrl: './login.component.html',
    styleUrls: ['./login.component.css']
})
export class LoginComponent {
    username = '';
    password = '';

    private readonly ADMIN_USER = 'admin';
    private readonly ADMIN_PASS = 'admin';

    error = '';

    constructor(
        private router: Router,
        public themeService: ThemeService
    ) { }

    toggleTheme(): void {
        this.themeService.toggle();
    }

    login() {
        this.error = '';
        if (this.username === this.ADMIN_USER && this.password === this.ADMIN_PASS) {
            this.router.navigate(['/selector']);
        } else {
            this.error = 'Identifiants invalides';
        }
    }
}
