import { isPlatformBrowser } from '@angular/common';
import {
  Component,
  DestroyRef,
  ElementRef,
  PLATFORM_ID,
  afterNextRender,
  effect,
  inject,
  input,
  viewChild,
} from '@angular/core';
import { LineChart } from 'echarts/charts';
import {
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
} from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import type { EChartsCoreOption } from 'echarts/core';

echarts.use([
  LineChart,
  GridComponent,
  TooltipComponent,
  MarkLineComponent,
  MarkAreaComponent,
  MarkPointComponent,
  CanvasRenderer,
]);

@Component({
  selector: 'app-echart',
  template: `
    <div
      #chartContainer
      class="echart-container"
      [style.height]="height()"
      role="img"
      [attr.aria-label]="ariaLabel()"
    ></div>
  `,
  styles: `
    :host {
      display: block;
      width: 100%;
    }

    .echart-container {
      width: 100%;
    }
  `,
})
export class EchartComponent {
  private readonly platformId = inject(PLATFORM_ID);
  private readonly destroyRef = inject(DestroyRef);
  private readonly containerRef = viewChild<ElementRef<HTMLDivElement>>('chartContainer');

  readonly option = input.required<EChartsCoreOption>();
  readonly height = input<string>('320px');
  readonly ariaLabel = input<string>('Chart');

  private chart: echarts.ECharts | null = null;
  private resizeObserver: ResizeObserver | null = null;

  constructor() {
    afterNextRender(() => {
      if (!isPlatformBrowser(this.platformId)) {
        return;
      }
      const el = this.containerRef()?.nativeElement;
      if (!el) {
        return;
      }

      const instance = echarts.init(el);
      this.chart = instance;
      instance.setOption(this.option(), { notMerge: true });

      if (typeof ResizeObserver !== 'undefined') {
        const observer = new ResizeObserver(() => {
          this.chart?.resize();
        });
        observer.observe(el);
        this.resizeObserver = observer;
      }
    });

    effect(() => {
      const nextOption = this.option();
      if (this.chart) {
        this.chart.setOption(nextOption, { notMerge: true });
      }
    });

    this.destroyRef.onDestroy(() => {
      this.resizeObserver?.disconnect();
      this.resizeObserver = null;
      this.chart?.dispose();
      this.chart = null;
    });
  }
}
