import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', loadComponent: () => import('./login/login.component').then(m => m.LoginComponent) },
  { path: 'selector', loadComponent: () => import('./selector/selector.component').then(m => m.SelectorComponent) },
  { path: 'translate', loadComponent: () => import('./translate/translate.component').then(m => m.TranslateComponent) }
];
