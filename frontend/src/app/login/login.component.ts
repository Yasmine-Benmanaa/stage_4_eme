import { Component } from '@angular/core';
import { Router } from '@angular/router';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ThemeService } from '../services/theme.service';
import { AuthService, UserProfile } from '../services/auth.service';

type View = 'login' | 'register' | 'forgot' | 'forgot-success';

@Component({
    selector: 'app-login',
    standalone: true,
    imports: [CommonModule, FormsModule],
    templateUrl: './login.component.html',
    styleUrls: ['./login.component.css']
})
export class LoginComponent {

    // ── Vue active ────────────────────────────────────────────────────────────
    view: View = 'login';

    // ── Formulaire connexion ──────────────────────────────────────────────────
    loginEmail = '';
    loginPassword = '';
    showLoginPwd = false;

    // ── Formulaire inscription ────────────────────────────────────────────────
    regFirstName = '';
    regLastName = '';
    regEmail = '';
    regPassword = '';
    regConfirm = '';
    regRole: UserProfile['role'] = 'enseignant';
    regDepartment = '';
    showRegPwd = false;
    showRegConfirm = false;
    pwdStrength = 0;
    pwdStrengthLabel = '';
    acceptTerms = false;

    // ── Formulaire mot de passe oublié ────────────────────────────────────────
    forgotEmail = '';
    forgotSuccess = '';

    // ── Erreurs & feedback ────────────────────────────────────────────────────
    loginError = '';
    registerError = '';
    registerSuccess = '';
    forgotError = '';
    isLoading = false;

    // ── Validation en direct ──────────────────────────────────────────────────
    emailDomainHint = '';
    emailValid = false;

    constructor(
        private router: Router,
        public themeService: ThemeService,
        private auth: AuthService
    ) {
        // Rediriger si déjà connecté
        if (this.auth.isLoggedIn()) {
            this.router.navigate(['/selector']);
        }
    }

    // ── Navigation entre vues ─────────────────────────────────────────────────

    goTo(view: View): void {
        this.view = view;
        this.clearErrors();
    }

    clearErrors(): void {
        this.loginError = '';
        this.registerError = '';
        this.registerSuccess = '';
        this.forgotError = '';
        this.forgotSuccess = '';
    }

    toggleTheme(): void {
        this.themeService.toggle();
    }

    // ── Connexion ─────────────────────────────────────────────────────────────

    onLogin(): void {
        this.loginError = '';
        if (!this.loginEmail.trim()) {
            this.loginError = 'Veuillez saisir votre adresse email.';
            return;
        }
        if (!this.loginPassword) {
            this.loginError = 'Veuillez saisir votre mot de passe.';
            return;
        }

        this.isLoading = true;
        // Simulation d'un délai réseau (POC)
        setTimeout(() => {
            const result = this.auth.login(this.loginEmail.trim(), this.loginPassword);
            this.isLoading = false;
            if (result.success) {
                this.router.navigate(['/selector']);
            } else {
                this.loginError = result.message;
            }
        }, 600);
    }

    // ── Inscription ───────────────────────────────────────────────────────────

    onEmailInput(): void {
        const email = this.regEmail.trim().toLowerCase();
        if (!email) {
            this.emailDomainHint = '';
            this.emailValid = false;
            return;
        }
        const check = this.auth.validateEmail(email);
        this.emailValid = check.valid;
        this.emailDomainHint = check.valid ? '' : check.message;
    }

    onPasswordInput(): void {
        if (!this.regPassword) {
            this.pwdStrength = 0;
            this.pwdStrengthLabel = '';
            return;
        }
        const check = this.auth.validatePassword(this.regPassword);
        this.pwdStrength = check.strength;
        const labels = ['', 'Très faible', 'Faible', 'Moyen', 'Fort', 'Très fort'];
        this.pwdStrengthLabel = labels[Math.min(check.strength, 5)] ?? '';
    }

    onRegister(): void {
        this.registerError = '';
        this.registerSuccess = '';

        if (!this.acceptTerms) {
            this.registerError = 'Vous devez accepter les conditions d\'utilisation.';
            return;
        }

        this.isLoading = true;
        setTimeout(() => {
            const result = this.auth.register({
                firstName: this.regFirstName,
                lastName: this.regLastName,
                email: this.regEmail,
                password: this.regPassword,
                confirmPassword: this.regConfirm,
                role: this.regRole,
                department: this.regDepartment,
            });
            this.isLoading = false;
            if (result.success) {
                this.registerSuccess = result.message;
                // Basculer vers login après 2s
                setTimeout(() => this.goTo('login'), 2000);
            } else {
                this.registerError = result.message;
            }
        }, 700);
    }

    // ── Mot de passe oublié ───────────────────────────────────────────────────

    onForgot(): void {
        this.forgotError = '';
        if (!this.forgotEmail.trim()) {
            this.forgotError = 'Veuillez saisir votre adresse email.';
            return;
        }

        this.isLoading = true;
        setTimeout(() => {
            const result = this.auth.requestPasswordReset(this.forgotEmail.trim());
            this.isLoading = false;
            if (result.success) {
                this.forgotSuccess = result.message;
                this.view = 'forgot-success';
            } else {
                this.forgotError = result.message;
            }
        }, 800);
    }

    // ── Helpers UI ────────────────────────────────────────────────────────────

    getPwdStrengthClass(): string {
        if (this.pwdStrength <= 1) return 'weak';
        if (this.pwdStrength <= 2) return 'fair';
        if (this.pwdStrength <= 3) return 'good';
        return 'strong';
    }

    getPwdStrengthWidth(): number {
        return Math.round((Math.min(this.pwdStrength, 5) / 5) * 100);
    }
}
