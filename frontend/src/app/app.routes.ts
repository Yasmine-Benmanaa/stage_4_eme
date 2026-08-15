import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', loadComponent: () => import('./login/login.component').then(m => m.LoginComponent) },
  { path: 'selector', loadComponent: () => import('./selector/selector.component').then(m => m.SelectorComponent) },
  { path: 'translate', loadComponent: () => import('./translate/translate.component').then(m => m.TranslateComponent) },
  { path: 'audit', loadComponent: () => import('./audit/audit.component').then(m => m.AuditComponent) },
  { path: 'compare', loadComponent: () => import('./compare/compare.component').then(m => m.ComparisonComponent) },
  { path: 'chat', loadComponent: () => import('./chat/chat.component').then(m => m.ChatComponent) },
  { path: 'profile', loadComponent: () => import('./profile/profile.component').then(m => m.ProfileComponent) }
];
