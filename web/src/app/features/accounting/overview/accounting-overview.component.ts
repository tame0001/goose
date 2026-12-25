import { CurrencyPipe, DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import type { EChartsCoreOption } from 'echarts/core';
import {
  Currency,
  CurrencyLiquiditySummary,
  LiquidCashTrendPoint,
  LiquidCashTrendResponse,
  LiquiditySummaryResponse,
} from '../../../core/models/accounting.model';
import { AccountingService } from '../../../core/services/accounting.service';
import { EchartComponent } from '../../../shared/components/echart/echart.component';

function escapeHtml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function formatShortDate(isoDate: string): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(date);
}

function formatMoney(value: number, currency: Currency): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

function formatCompactMoney(value: number, currency: Currency): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value);
}

@Component({
  selector: 'app-accounting-overview',
  imports: [
    CurrencyPipe,
    DecimalPipe,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    EchartComponent,
  ],
  templateUrl: './accounting-overview.component.html',
  styleUrl: './accounting-overview.component.scss',
})
export class AccountingOverviewComponent implements OnInit {
  private readonly accountingService = inject(AccountingService);

  protected readonly liquidity = signal<LiquiditySummaryResponse | null>(null);
  protected readonly trend = signal<LiquidCashTrendResponse | null>(null);

  protected readonly selectedCurrency = signal<Currency | null>(null);

  protected readonly loading = signal(false);
  protected readonly trendLoading = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly trendError = signal<string | null>(null);

  protected readonly currencyOptions = computed<Currency[]>(
    () => this.liquidity()?.currencies.map((item) => item.currency) ?? [],
  );

  protected readonly activeCurrencySummary = computed<CurrencyLiquiditySummary | null>(() => {
    const items = this.liquidity()?.currencies ?? [];
    if (items.length === 0) {
      return null;
    }
    const curr = this.selectedCurrency();
    return items.find((item) => item.currency === curr) ?? items[0];
  });

  protected readonly liquidCashChartOption = computed<EChartsCoreOption | null>(() => {
    const data = this.trend();
    if (!data || data.timeline.length === 0) {
      return null;
    }

    const timeline = data.timeline;
    const dates = timeline.map((pt) => pt.date);
    const todayIso = data.as_of_date;
    const currency = data.currency;
    const pointByDate = new Map<string, LiquidCashTrendPoint>();
    for (const pt of timeline) {
      pointByDate.set(pt.date, pt);
    }

    const actualSeries = timeline.map((pt) => {
      if (pt.date > todayIso) {
        return null;
      }
      const val = Number(pt.ending_balance);
      const net = Number(pt.net_delta);
      if (pt.events.length > 0) {
        return {
          value: val,
          symbol: 'circle',
          symbolSize: 8,
          itemStyle: {
            color: net < 0 ? '#ba1a1a' : '#15803d',
            borderColor: '#ffffff',
            borderWidth: 1.5,
          },
        };
      }
      if (pt.date === todayIso) {
        return {
          value: val,
          symbol: 'circle',
          symbolSize: 7,
          itemStyle: { color: '#2563eb', borderColor: '#ffffff', borderWidth: 1.5 },
        };
      }
      return { value: val, symbolSize: 0 };
    });

    const projectedSeries = timeline.map((pt) => {
      if (pt.date < todayIso) {
        return null;
      }
      const val = Number(pt.ending_balance);
      if (pt.date === todayIso) {
        return { value: val, symbolSize: 0 };
      }
      if (pt.events.length > 0 || pt.below_zero) {
        const net = Number(pt.net_delta);
        const isOutflow = pt.below_zero || net < 0;
        return {
          value: val,
          symbol: 'circle',
          symbolSize: 8,
          itemStyle: {
            color: isOutflow ? '#ba1a1a' : '#15803d',
            borderColor: '#ffffff',
            borderWidth: 1.5,
          },
        };
      }
      return { value: val, symbolSize: 0 };
    });

    const markLineData: Record<string, unknown>[] = [
      {
        xAxis: todayIso,
        label: {
          show: true,
          formatter: 'Today',
          position: 'insideEndTop',
          color: '#374151',
          fontSize: 11,
          fontWeight: 600,
        },
        lineStyle: { color: '#6b7280', type: 'dashed', width: 1.25 },
      },
    ];

    if (data.has_overdraft_risk) {
      markLineData.push({
        yAxis: 0,
        label: {
          show: true,
          formatter: formatMoney(0, currency),
          position: 'insideStartTop',
          color: '#ba1a1a',
          fontSize: 11,
        },
        lineStyle: { color: '#ba1a1a', type: 'solid', width: 1.25 },
      });
    }

    const markAreaData =
      data.end_date > todayIso
        ? [
            [
              { xAxis: todayIso, itemStyle: { color: 'rgba(37, 99, 235, 0.04)' } },
              { xAxis: data.end_date },
            ],
          ]
        : [];

    return {
      animationDuration: 300,
      grid: { top: 28, right: 20, bottom: 28, left: 68 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#ffffff',
        borderColor: '#d1d5db',
        borderWidth: 1,
        textStyle: { color: '#111827', fontSize: 12 },
        extraCssText:
          'max-width: 320px; white-space: normal; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);',
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [];
          const first = list[0] as { axisValue?: string } | undefined;
          const dateKey = first?.axisValue;
          if (!dateKey) {
            return '';
          }
          const pt = pointByDate.get(dateKey);
          if (!pt) {
            return '';
          }

          const phase = pt.date === todayIso ? 'Today' : pt.is_projected ? 'Projected' : 'Actual';
          const net = Number(pt.net_delta);
          const netHtml =
            net === 0
              ? ''
              : `<div style="font-size:11px;color:${net > 0 ? '#15803d' : '#ba1a1a'};margin-top:2px;">` +
                `Net: ${net > 0 ? '+' : ''}${escapeHtml(formatMoney(net, currency))}</div>`;

          const eventsHtml =
            pt.events.length === 0
              ? ''
              : `<div style="margin-top:6px;padding-top:6px;border-top:1px solid #e5e7eb;">` +
                pt.events
                  .map((ev) => {
                    const delta = Number(ev.signed_delta);
                    const sign = delta >= 0 ? '+' : '-';
                    const color = delta >= 0 ? '#15803d' : '#ba1a1a';
                    const acct = ev.account_name
                      ? ` <span style="color:#6b7280;">(${escapeHtml(ev.account_name)})</span>`
                      : '';
                    return (
                      `<div style="display:flex;justify-content:space-between;gap:12px;margin-top:2px;font-size:11px;">` +
                      `<span style="overflow:hidden;text-overflow:ellipsis;">${escapeHtml(ev.label)}${acct}</span>` +
                      `<span style="font-variant-numeric:tabular-nums;color:${color};font-weight:600;white-space:nowrap;">` +
                      `${sign}${escapeHtml(formatMoney(Math.abs(delta), currency))}</span></div>`
                    );
                  })
                  .join('') +
                `</div>`;

          return (
            `<div>` +
            `<div style="display:flex;justify-content:space-between;gap:12px;margin-bottom:4px;">` +
            `<strong>${escapeHtml(formatShortDate(pt.date))}</strong>` +
            `<span style="font-size:11px;color:#6b7280;">${phase}</span></div>` +
            `<div style="font-size:13px;font-weight:600;font-variant-numeric:tabular-nums;">` +
            `${escapeHtml(formatMoney(Number(pt.ending_balance), currency))}</div>` +
            netHtml +
            eventsHtml +
            `</div>`
          );
        },
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: dates,
        axisLine: { lineStyle: { color: '#d1d5db' } },
        axisLabel: {
          color: '#6b7280',
          fontSize: 11,
          formatter: (val: string) => formatShortDate(val),
        },
      },
      yAxis: {
        type: 'value',
        scale: false,
        splitLine: { lineStyle: { color: '#e5e7eb', type: 'dashed' } },
        axisLabel: {
          color: '#6b7280',
          fontSize: 11,
          formatter: (val: number) => formatCompactMoney(val, currency),
        },
      },
      series: [
        {
          name: 'Actual',
          type: 'line',
          data: actualSeries,
          smooth: false,
          showSymbol: true,
          lineStyle: { color: '#2563eb', width: 2.5 },
          itemStyle: { color: '#2563eb' },
          areaStyle: { color: 'rgba(37, 99, 235, 0.10)' },
          markLine: {
            symbol: ['none', 'none'],
            silent: true,
            animation: false,
            data: markLineData,
          },
          markArea: {
            silent: true,
            data: markAreaData,
          },
        },
        {
          name: 'Projected',
          type: 'line',
          data: projectedSeries,
          smooth: false,
          showSymbol: true,
          lineStyle: { color: '#2563eb', width: 2.5, type: 'dashed' },
          itemStyle: { color: '#2563eb' },
          areaStyle: { color: 'rgba(37, 99, 235, 0.05)' },
        },
      ],
    };
  });

  ngOnInit(): void {
    this.loadDashboard();
  }

  protected loadDashboard(): void {
    this.loading.set(true);
    this.errorMessage.set(null);

    this.accountingService.getLiquiditySummary().subscribe({
      next: (liquidity) => {
        this.liquidity.set(liquidity);
        this.loading.set(false);

        const currencies = liquidity.currencies;
        if (currencies.length === 0) {
          this.selectedCurrency.set(null);
          this.trend.set(null);
          return;
        }

        const currentCurr = this.selectedCurrency();
        const resolvedSummary =
          currencies.find((item) => item.currency === currentCurr) ?? currencies[0];
        this.selectedCurrency.set(resolvedSummary.currency);
        this.loadLiquidCashTrend(resolvedSummary.currency);
      },
      error: () => {
        this.errorMessage.set('Unable to load accounting overview. Please try again.');
        this.loading.set(false);
      },
    });
  }

  protected onCurrencyChange(currency: Currency): void {
    this.selectedCurrency.set(currency);
    this.loadLiquidCashTrend(currency);
  }

  protected isRatioInsufficient(ratio: number | null): boolean {
    return ratio !== null && ratio < 1;
  }

  protected isRatioHealthy(ratio: number | null): boolean {
    return ratio !== null && ratio >= 1;
  }

  protected checkingCashTotal(summary: CurrencyLiquiditySummary): number {
    return summary.accounts
      .filter((acct) => acct.account_type === 'checking')
      .reduce((sum, acct) => sum + Number(acct.available_balance), 0);
  }

  private loadLiquidCashTrend(currency: Currency): void {
    this.trendLoading.set(true);
    this.trendError.set(null);

    this.accountingService
      .getLiquidCashTrend({
        currency,
        pastDays: 30,
        futureDays: 30,
      })
      .subscribe({
        next: (response) => {
          this.trend.set(response);
          this.trendLoading.set(false);
        },
        error: () => {
          this.trend.set(null);
          this.trendError.set('Unable to load 60-day liquid cash trend.');
          this.trendLoading.set(false);
        },
      });
  }
}
