import React, { useEffect, useRef } from "react";
import * as echarts from "echarts";

export interface ChartSeriesInput {
  name: string;
  color: string;
  data: Array<[number, number]>;
}

export function LiveLineChart({
  title,
  unit,
  series,
  height = 240,
}: {
  title: string;
  unit: string;
  series: ChartSeriesInput[];
  height?: number;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const chart = echarts.init(containerRef.current);
    chartRef.current = chart;
    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(containerRef.current);
    return () => {
      ro.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!chartRef.current) return;
    chartRef.current.setOption(
      {
        backgroundColor: "transparent",
        animation: false,
        title: { text: title, textStyle: { color: "#cbd5e1", fontSize: 12, fontWeight: 500 }, left: 4, top: 2 },
        tooltip: { trigger: "axis", backgroundColor: "#0f172a", borderColor: "#334155", textStyle: { color: "#e2e8f0" } },
        legend: { right: 8, top: 2, textStyle: { color: "#94a3b8", fontSize: 11 } },
        grid: { left: 52, right: 16, top: 34, bottom: 26 },
        xAxis: {
          type: "value",
          name: "Tick",
          nameTextStyle: { color: "#64748b", fontSize: 10 },
          axisLabel: { color: "#94a3b8", fontSize: 10 },
          splitLine: { lineStyle: { color: "#1e293b" } },
        },
        yAxis: {
          type: "value",
          name: unit,
          nameTextStyle: { color: "#64748b", fontSize: 10 },
          axisLabel: { color: "#94a3b8", fontSize: 10 },
          splitLine: { lineStyle: { color: "#1e293b" } },
        },
        series: series.map((s) => ({
          name: s.name,
          type: "line",
          showSymbol: false,
          smooth: false,
          lineStyle: { width: 2, color: s.color },
          itemStyle: { color: s.color },
          data: s.data,
        })),
      },
      { notMerge: true }
    );
  }, [title, unit, series]);

  return <div ref={containerRef} style={{ height }} className="w-full" />;
}
