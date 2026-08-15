import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';
import { AuthService, UserProfile } from '../services/auth.service';

type ProfileTab = 'info' | 'security' | 'activity';

// ─── Clés localStorage pour les statistiques ──────────────────────────────────
const STAT_KEYS = {
  generations: 'smg_stat_generations',
  translations: 'smg_stat_translations',
  audits: 'smg_stat_audits',
  comparisons: 'smg_stat_comparisons',
  chatSessions: 'smg_stat_chat',
};

// ─── Clé localStorage pour l'historique d'activité ───────────────────────────
const ACTIVITY_KEY = 'smg_activity_log';
const MAX_ACTIVITY = 20; // garder les 20 dernières entrées

// ─── Utilitaires statistiques (utilisés aussi depuis les autres composants) ───
export function incrementStat(key: keyof typeof STAT_KEYS): void {
  const prev = parseInt(localStorage.getItem(STAT_KEYS[key]) ?? '0', 10);
  localStorage.setItem(STAT_KEYS[key], String(prev + 1));
}

export function addActivityEntry(icon: string, action: string): void {
  const raw = localStorage.getItem(ACTIVITY_KEY);
  const log: { icon: string; action: string; date: string }[] = raw
    ? JSON.parse(raw)
    : [];
  log.unshift({ icon, action, date: new Date().toISOString() });
  localStorage.setItem(ACTIVITY_KEY, JSON.stringify(log.slice(0, MAX_ACTIVITY)));
}

// ─── Composant ────────────────────────────────────────────────────────────────

@Component({
  selector: 'app-profile',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './profile.component.html',
  styleUrls: ['./profile.component.css']
})
export class ProfileComponent implements OnInit {

  user: UserProfile | null = null;
  activeTab: ProfileTab = 'info';

  // ── Edition profil ──────────────────────────────────────────────────────
  editMode = false;
  editFirstName = '';
  editLastName = '';
  editDepartment = '';
  editRole: UserProfile['role'] = 'enseignant';
  profileSuccess = '';
  profileError = '';

  // ── Changement de mot de passe ──────────────────────────────────────────
  currentPwd = '';
  newPwd = '';
  confirmPwd = '';
  showCurrent = false;
  showNew = false;
  showConfirm = false;
  pwdStrength = 0;
  pwdStrengthLabel = '';
  pwdSuccess = '';
  pwdError = '';

  // ── Activité & stats ────────────────────────────────────────────────────
  activityLog: { icon: string; action: string; date: string }[] = [];
  stats = { generations: 0, translations: 0, audits: 0, comparisons: 0, chatSessions: 0 };

  constructor(
    public themeService: ThemeService,
    private auth: AuthService,
    private router: Router
  ) { }

  ngOnInit(): void {
    this.user = this.auth.getCurrentUser();
    if (!this.user) {
      this.router.navigate(['/']);
      return;
    }
    this._initEditFields();
    this._loadStats();
    this._loadActivityLog();
  }

  // ── Navigation ──────────────────────────────────────────────────────────

  navigateTo(path: string): void { this.router.navigate([path]); }
  toggleTheme(): void { this.themeService.toggle(); }

  setTab(tab: ProfileTab): void {
    this.activeTab = tab;
    this.profileSuccess = '';
    this.profileError = '';
    this.pwdSuccess = '';
    this.pwdError = '';
    // Rafraîchir les stats à chaque ouverture de l'onglet activité
    if (tab === 'activity') {
      this._loadStats();
      this._loadActivityLog();
    }
  }

  // ── Edition profil ──────────────────────────────────────────────────────

  private _initEditFields(): void {
    if (!this.user) return;
    this.editFirstName = this.user.firstName;
    this.editLastName = this.user.lastName;
    this.editDepartment = this.user.department;
    this.editRole = this.user.role;
  }

  startEdit(): void {
    this._initEditFields();
    this.editMode = true;
    this.profileSuccess = '';
    this.profileError = '';
  }

  cancelEdit(): void {
    this.editMode = false;
    this._initEditFields();
  }

  saveProfile(): void {
    this.profileError = '';
    this.profileSuccess = '';

    if (!this.editFirstName.trim() || !this.editLastName.trim()) {
      this.profileError = 'Le prénom et le nom sont obligatoires.';
      return;
    }

    const result = this.auth.updateProfile({
      firstName: this.editFirstName,
      lastName: this.editLastName,
      department: this.editDepartment,
      role: this.editRole,
    });

    if (result.success) {
      this.user = result.user!;
      this.editMode = false;
      this.profileSuccess = 'Profil mis à jour avec succès.';
      setTimeout(() => (this.profileSuccess = ''), 4000);
    } else {
      this.profileError = result.message;
    }
  }

  // ── Mot de passe ────────────────────────────────────────────────────────

  onNewPwdInput(): void {
    if (!this.newPwd) { this.pwdStrength = 0; this.pwdStrengthLabel = ''; return; }
    const check = this.auth.validatePassword(this.newPwd);
    this.pwdStrength = check.strength;
    const labels = ['', 'Très faible', 'Faible', 'Moyen', 'Fort', 'Très fort'];
    this.pwdStrengthLabel = labels[Math.min(check.strength, 5)];
  }

  changePassword(): void {
    this.pwdError = '';
    this.pwdSuccess = '';

    if (!this.currentPwd) { this.pwdError = 'Saisissez votre mot de passe actuel.'; return; }
    if (!this.newPwd) { this.pwdError = 'Saisissez le nouveau mot de passe.'; return; }
    if (this.newPwd !== this.confirmPwd) {
      this.pwdError = 'Les nouveaux mots de passe ne correspondent pas.'; return;
    }

    const result = this.auth.changePassword(this.currentPwd, this.newPwd);
    if (result.success) {
      this.pwdSuccess = result.message;
      this.currentPwd = ''; this.newPwd = ''; this.confirmPwd = '';
      this.pwdStrength = 0; this.pwdStrengthLabel = '';
      setTimeout(() => (this.pwdSuccess = ''), 5000);
    } else {
      this.pwdError = result.message;
    }
  }

  // ── Déconnexion ─────────────────────────────────────────────────────────

  logout(): void {
    this.auth.logout();
    this.router.navigate(['/']);
  }

  // ── Stats & activité ────────────────────────────────────────────────────

  private _loadStats(): void {
    this.stats = {
      generations: parseInt(localStorage.getItem(STAT_KEYS.generations) ?? '0', 10),
      translations: parseInt(localStorage.getItem(STAT_KEYS.translations) ?? '0', 10),
      audits: parseInt(localStorage.getItem(STAT_KEYS.audits) ?? '0', 10),
      comparisons: parseInt(localStorage.getItem(STAT_KEYS.comparisons) ?? '0', 10),
      chatSessions: parseInt(localStorage.getItem(STAT_KEYS.chatSessions) ?? '0', 10),
    };
  }

  private _loadActivityLog(): void {
    const raw = localStorage.getItem(ACTIVITY_KEY);
    if (raw) {
      this.activityLog = JSON.parse(raw);
    } else {
      // Historique vide par défaut — plus de données simulées
      this.activityLog = [];
    }
  }

  // ── Helpers ─────────────────────────────────────────────────────────────

  getInitials(): string {
    return this.user ? this.auth.getInitials(this.user) : '?';
  }

  getRoleLabel(): string {
    return this.user ? this.auth.getRoleLabel(this.user.role) : '';
  }

  getRoleBadgeClass(): string {
    const map: Record<string, string> = {
      admin: 'badge-admin',
      coordinateur: 'badge-coord',
      enseignant: 'badge-teacher',
    };
    return map[this.user?.role ?? ''] ?? '';
  }

  formatDate(iso?: string): string {
    if (!iso) return '—';
    return new Date(iso).toLocaleDateString('fr-FR', {
      day: '2-digit', month: 'long', year: 'numeric',
      hour: '2-digit', minute: '2-digit',
    });
  }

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
