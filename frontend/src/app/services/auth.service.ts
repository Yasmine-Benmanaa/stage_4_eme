/**
 * auth.service.ts
 * ===============
 * Service d'authentification local — stockage dans localStorage.
 *
 * Fonctionnalités :
 *   - Inscription avec validation email @esprit.tn
 *   - Connexion avec email + mot de passe
 *   - "Mot de passe oublié" (simulation : réinitialisation locale)
 *   - Session persistante (token simple dans localStorage)
 *   - Profil utilisateur modifiable (nom, poste, département)
 *   - Déconnexion
 *
 * Note : Ceci est un POC frontend-only. Dans une vraie application,
 * remplacer localStorage par des appels à un backend sécurisé.
 */

import { Injectable } from '@angular/core';

// ─── Interfaces ───────────────────────────────────────────────────────────────

export interface UserProfile {
  id: string;
  firstName: string;
  lastName: string;
  email: string;          // doit finir par @esprit.tn
  role: 'enseignant' | 'coordinateur' | 'admin';
  department: string;
  avatar?: string;        // initiales ou URL
  createdAt: string;      // ISO date string
  lastLogin?: string;
}

interface StoredUser extends UserProfile {
  passwordHash: string;   // hash simple (sha-like) — POC uniquement
}

export interface AuthResult {
  success: boolean;
  message: string;
  user?: UserProfile;
}

// ─── Constants ────────────────────────────────────────────────────────────────

const STORAGE_KEYS = {
  USERS:   'smg_users',
  SESSION: 'smg_session',
} as const;

const ESPRIT_DOMAIN = '@esprit.tn';

// Compte admin pré-créé pour le POC
const SEED_ADMIN: StoredUser = {
  id: 'admin-001',
  firstName: 'Admin',
  lastName: 'ESPRIT',
  email: 'admin@esprit.tn',
  role: 'admin',
  department: 'Direction Pédagogique',
  createdAt: new Date().toISOString(),
  passwordHash: _hash('Admin@2025'),
};

// ─── Service ──────────────────────────────────────────────────────────────────

@Injectable({ providedIn: 'root' })
export class AuthService {

  // ── Helpers internes ────────────────────────────────────────────────────

  private loadUsers(): StoredUser[] {
    try {
      const raw = localStorage.getItem(STORAGE_KEYS.USERS);
      if (!raw) return [SEED_ADMIN];
      const users: StoredUser[] = JSON.parse(raw);
      // S'assurer que l'admin existe toujours
      if (!users.find(u => u.id === SEED_ADMIN.id)) {
        users.unshift(SEED_ADMIN);
        this.saveUsers(users);
      }
      return users;
    } catch {
      return [SEED_ADMIN];
    }
  }

  private saveUsers(users: StoredUser[]): void {
    localStorage.setItem(STORAGE_KEYS.USERS, JSON.stringify(users));
  }

  // ── Validation ──────────────────────────────────────────────────────────

  validateEmail(email: string): { valid: boolean; message: string } {
    if (!email || !email.trim()) {
      return { valid: false, message: 'L\'adresse email est obligatoire.' };
    }
    const trimmed = email.trim().toLowerCase();
    const emailRegex = /^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$/;
    if (!emailRegex.test(trimmed)) {
      return { valid: false, message: 'Format d\'email invalide.' };
    }
    if (!trimmed.endsWith(ESPRIT_DOMAIN)) {
      return {
        valid: false,
        message: `Seules les adresses ${ESPRIT_DOMAIN} sont autorisées sur cette plateforme.`,
      };
    }
    return { valid: true, message: '' };
  }

  validatePassword(password: string): { valid: boolean; message: string; strength: number } {
    if (!password) return { valid: false, message: 'Le mot de passe est obligatoire.', strength: 0 };
    if (password.length < 8) return { valid: false, message: 'Minimum 8 caractères.', strength: 1 };

    let strength = 0;
    if (password.length >= 8)  strength++;
    if (password.length >= 12) strength++;
    if (/[A-Z]/.test(password)) strength++;
    if (/[0-9]/.test(password)) strength++;
    if (/[^A-Za-z0-9]/.test(password)) strength++;

    if (strength < 2) {
      return { valid: false, message: 'Mot de passe trop faible. Ajoutez des majuscules, chiffres ou symboles.', strength };
    }
    return { valid: true, message: '', strength };
  }

  // ── Inscription ─────────────────────────────────────────────────────────

  register(params: {
    firstName: string;
    lastName: string;
    email: string;
    password: string;
    confirmPassword: string;
    role: UserProfile['role'];
    department: string;
  }): AuthResult {
    const emailCheck = this.validateEmail(params.email);
    if (!emailCheck.valid) return { success: false, message: emailCheck.message };

    const pwdCheck = this.validatePassword(params.password);
    if (!pwdCheck.valid) return { success: false, message: pwdCheck.message };

    if (params.password !== params.confirmPassword) {
      return { success: false, message: 'Les mots de passe ne correspondent pas.' };
    }
    if (!params.firstName.trim() || !params.lastName.trim()) {
      return { success: false, message: 'Le prénom et le nom sont obligatoires.' };
    }

    const users = this.loadUsers();
    const normalizedEmail = params.email.trim().toLowerCase();
    if (users.find(u => u.email.toLowerCase() === normalizedEmail)) {
      return { success: false, message: 'Cette adresse email est déjà utilisée.' };
    }

    const newUser: StoredUser = {
      id: `user-${Date.now()}`,
      firstName: params.firstName.trim(),
      lastName: params.lastName.trim(),
      email: normalizedEmail,
      role: params.role,
      department: params.department.trim() || 'Non spécifié',
      createdAt: new Date().toISOString(),
      passwordHash: _hash(params.password),
    };

    users.push(newUser);
    this.saveUsers(users);

    return { success: true, message: 'Compte créé avec succès. Vous pouvez maintenant vous connecter.' };
  }

  // ── Connexion ───────────────────────────────────────────────────────────

  login(email: string, password: string): AuthResult {
    const emailCheck = this.validateEmail(email);
    if (!emailCheck.valid) return { success: false, message: emailCheck.message };

    const users = this.loadUsers();
    const normalizedEmail = email.trim().toLowerCase();
    const user = users.find(u => u.email.toLowerCase() === normalizedEmail);

    if (!user) {
      return { success: false, message: 'Aucun compte trouvé avec cette adresse email.' };
    }
    if (user.passwordHash !== _hash(password)) {
      return { success: false, message: 'Mot de passe incorrect.' };
    }

    // Mettre à jour lastLogin
    user.lastLogin = new Date().toISOString();
    this.saveUsers(users);

    // Créer la session
    const { passwordHash, ...profile } = user;
    localStorage.setItem(STORAGE_KEYS.SESSION, JSON.stringify(profile));

    return { success: true, message: 'Connexion réussie.', user: profile };
  }

  // ── Mot de passe oublié (simulation) ────────────────────────────────────

  requestPasswordReset(email: string): AuthResult {
    const emailCheck = this.validateEmail(email);
    if (!emailCheck.valid) return { success: false, message: emailCheck.message };

    const users = this.loadUsers();
    const normalizedEmail = email.trim().toLowerCase();
    const user = users.find(u => u.email.toLowerCase() === normalizedEmail);

    if (!user) {
      // Message générique pour ne pas révéler si l'email existe
      return {
        success: true,
        message: `Si ce compte existe, un lien de réinitialisation a été envoyé à ${normalizedEmail}.`,
      };
    }

    // Simulation : on stocke un token temporaire (POC)
    const resetToken = `reset-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem(`smg_reset_${normalizedEmail}`, JSON.stringify({
      token: resetToken,
      expiry: Date.now() + 15 * 60 * 1000, // 15 min
    }));

    return {
      success: true,
      message: `Un lien de réinitialisation a été envoyé à ${normalizedEmail}. (POC : token = ${resetToken})`,
    };
  }

  resetPassword(email: string, newPassword: string, token: string): AuthResult {
    const stored = localStorage.getItem(`smg_reset_${email.toLowerCase()}`);
    if (!stored) return { success: false, message: 'Token invalide ou expiré.' };

    try {
      const { token: savedToken, expiry } = JSON.parse(stored);
      if (Date.now() > expiry) return { success: false, message: 'Le lien a expiré. Refaites une demande.' };
      if (token !== savedToken) return { success: false, message: 'Token invalide.' };
    } catch {
      return { success: false, message: 'Token corrompu.' };
    }

    const pwdCheck = this.validatePassword(newPassword);
    if (!pwdCheck.valid) return { success: false, message: pwdCheck.message };

    const users = this.loadUsers();
    const user = users.find(u => u.email.toLowerCase() === email.toLowerCase());
    if (!user) return { success: false, message: 'Compte introuvable.' };

    user.passwordHash = _hash(newPassword);
    this.saveUsers(users);
    localStorage.removeItem(`smg_reset_${email.toLowerCase()}`);

    return { success: true, message: 'Mot de passe réinitialisé avec succès.' };
  }

  // ── Session ─────────────────────────────────────────────────────────────

  getCurrentUser(): UserProfile | null {
    try {
      const raw = localStorage.getItem(STORAGE_KEYS.SESSION);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  isLoggedIn(): boolean {
    return this.getCurrentUser() !== null;
  }

  logout(): void {
    localStorage.removeItem(STORAGE_KEYS.SESSION);
  }

  // ── Profil ──────────────────────────────────────────────────────────────

  updateProfile(updates: Partial<Pick<UserProfile, 'firstName' | 'lastName' | 'department' | 'role'>>): AuthResult {
    const current = this.getCurrentUser();
    if (!current) return { success: false, message: 'Non connecté.' };

    const users = this.loadUsers();
    const user = users.find(u => u.id === current.id);
    if (!user) return { success: false, message: 'Utilisateur introuvable.' };

    if (updates.firstName !== undefined) user.firstName = updates.firstName.trim();
    if (updates.lastName  !== undefined) user.lastName  = updates.lastName.trim();
    if (updates.department !== undefined) user.department = updates.department.trim();
    if (updates.role !== undefined) user.role = updates.role;

    this.saveUsers(users);
    const { passwordHash, ...profile } = user;
    localStorage.setItem(STORAGE_KEYS.SESSION, JSON.stringify(profile));

    return { success: true, message: 'Profil mis à jour.', user: profile };
  }

  changePassword(currentPassword: string, newPassword: string): AuthResult {
    const current = this.getCurrentUser();
    if (!current) return { success: false, message: 'Non connecté.' };

    const users = this.loadUsers();
    const user = users.find(u => u.id === current.id);
    if (!user) return { success: false, message: 'Utilisateur introuvable.' };

    if (user.passwordHash !== _hash(currentPassword)) {
      return { success: false, message: 'Mot de passe actuel incorrect.' };
    }
    const check = this.validatePassword(newPassword);
    if (!check.valid) return { success: false, message: check.message };

    user.passwordHash = _hash(newPassword);
    this.saveUsers(users);
    return { success: true, message: 'Mot de passe modifié avec succès.' };
  }

  getInitials(user: UserProfile): string {
    return `${user.firstName.charAt(0)}${user.lastName.charAt(0)}`.toUpperCase();
  }

  getRoleLabel(role: UserProfile['role']): string {
    const map: Record<UserProfile['role'], string> = {
      enseignant: 'Enseignant',
      coordinateur: 'Coordinateur Pédagogique',
      admin: 'Administrateur',
    };
    return map[role] ?? role;
  }
}

// ─── Hash utilitaire (djb2 — POC uniquement, pas cryptographique) ─────────────

function _hash(input: string): string {
  let h = 5381;
  for (let i = 0; i < input.length; i++) {
    h = ((h << 5) + h) ^ input.charCodeAt(i);
    h = h >>> 0;
  }
  return h.toString(16).padStart(8, '0');
}
