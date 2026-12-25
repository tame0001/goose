import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';
import { routes } from './app.routes';
import { APP_VERSION } from './core/version';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    const app = fixture.componentInstance;
    expect(app).toBeTruthy();
  });

  it('should render the Goose toolbar and navigation links', async () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    await fixture.whenStable();
    const compiled = fixture.nativeElement as HTMLElement;
    expect(compiled.querySelector('.brand-title')?.textContent).toContain('Goose');
    expect(compiled.querySelector('.brand-version')?.textContent?.trim()).toBe(`v${APP_VERSION}`);
    expect(compiled.querySelector('a.brand')?.getAttribute('href')).toBe('/');
    const links = Array.from(compiled.querySelectorAll('.nav-links a')).map((el) =>
      el.textContent?.trim(),
    );
    expect(links[0]).toContain('Accounting');
    expect(links[1]).toContain('Add Stock');
  });

  it('should redirect root path to accounting overview', () => {
    const rootRoute = routes.find((r) => r.path === '' && r.pathMatch === 'full');
    expect(rootRoute?.redirectTo).toBe('accounting/overview');
  });
});
