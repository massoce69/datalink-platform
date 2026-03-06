import {
  Injectable, Logger, BadGatewayException, HttpException, HttpStatus,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import axios, { AxiosInstance, AxiosError } from 'axios';
import { v4 as uuidv4 } from 'uuid';

export const SERVICE_ROUTES: Record<string, string> = {
  '/auth':          'SVC_AUTH',
  '/ingest':        'SVC_INGESTION',
  '/graph':         'SVC_GRAPH',
  '/search':        'SVC_SEARCH',
  '/analytics':     'SVC_ANALYTICS',
  '/ml':            'SVC_ML',
  '/alerts':        'SVC_ALERTS',
  '/collab':        'SVC_COLLABORATION',
  '/geo':           'SVC_GEO',
  '/export':        'SVC_EXPORT',
  '/notify':        'SVC_NOTIFICATION',
};

// Simple in-memory rate limiter (per IP, sliding window)
interface RateWindow { count: number; resetAt: number; }
const RATE_WINDOWS = new Map<string, RateWindow>();
const RATE_LIMIT   = 200;   // requests per window
const RATE_WINDOW  = 60_000; // ms

function checkRateLimit(ip: string): void {
  const now  = Date.now();
  let window = RATE_WINDOWS.get(ip);
  if (!window || now > window.resetAt) {
    window = { count: 0, resetAt: now + RATE_WINDOW };
    RATE_WINDOWS.set(ip, window);
  }
  window.count++;
  if (window.count > RATE_LIMIT) {
    throw new HttpException({ message: 'Rate limit exceeded', retryAfter: Math.ceil((window.resetAt - now) / 1000) }, HttpStatus.TOO_MANY_REQUESTS);
  }
}

// Request metrics store (last 1000)
export interface RequestMetric {
  id: string; method: string; path: string; statusCode: number;
  durationMs: number; ip: string; ts: string; service: string;
}
const METRICS: RequestMetric[] = [];

function recordMetric(m: RequestMetric) {
  METRICS.push(m);
  if (METRICS.length > 1000) METRICS.shift();
}

@Injectable()
export class ProxyService {
  private readonly logger = new Logger(ProxyService.name);
  private readonly clients: Map<string, AxiosInstance> = new Map();

  constructor(private readonly config: ConfigService) {
    const defaults: Record<string, number> = {
      '/auth': 3001, '/ingest': 8001, '/graph': 8002, '/search': 8003,
      '/analytics': 8004, '/ml': 8005, '/alerts': 8006, '/collab': 8010,
      '/geo': 8007, '/export': 8008, '/notify': 8009,
    };
    for (const [path, envKey] of Object.entries(SERVICE_ROUTES)) {
      const baseURL = this.config.get<string>(envKey, `http://localhost:${defaults[path] ?? 9000}`);
      this.clients.set(path, axios.create({
        baseURL,
        timeout: 60_000,
        maxContentLength: 50 * 1024 * 1024,  // 50 MB
      }));
    }
  }

  async forward(
    servicePath: string,
    method: string,
    path: string,
    body: unknown,
    headers: Record<string, string>,
    ip: string,
  ): Promise<{ data: unknown; status: number; headers: Record<string, string> }> {
    checkRateLimit(ip);

    const client = this.clients.get(servicePath);
    if (!client) throw new BadGatewayException(`No route configured for service path: ${servicePath}`);

    const requestId = uuidv4();
    const startMs   = Date.now();

    const forwardHeaders: Record<string, string> = { ...headers };
    delete forwardHeaders['host'];
    delete forwardHeaders['content-length'];
    forwardHeaders['x-request-id']    = requestId;
    forwardHeaders['x-forwarded-by']  = 'datalink-gateway';
    forwardHeaders['x-forwarded-for'] = ip;

    this.logger.log(`[${requestId}] ${method} ${servicePath}${path}  forwarding`);

    let statusCode = 500;
    try {
      const response = await client.request({
        method,
        url: path || '/',
        data: ['GET', 'HEAD', 'DELETE'].includes(method.toUpperCase()) ? undefined : body,
        headers: forwardHeaders,
        validateStatus: () => true,  // let all statuses through
      });

      statusCode = response.status;
      const duration = Date.now() - startMs;

      recordMetric({
        id: requestId, method, path: `${servicePath}${path}`,
        statusCode, durationMs: duration, ip, ts: new Date().toISOString(),
        service: servicePath,
      });

      this.logger.log(`[${requestId}] ${method} ${servicePath}${path}  ${statusCode} (${duration}ms)`);

      // Normalize response headers
      const resHeaders: Record<string, string> = {};
      for (const [k, v] of Object.entries(response.headers)) {
        if (typeof v === 'string' && !['transfer-encoding', 'connection'].includes(k)) {
          resHeaders[k] = v;
        }
      }
      resHeaders['x-request-id'] = requestId;

      return { data: response.data, status: statusCode, headers: resHeaders };
    } catch (err: any) {
      const duration = Date.now() - startMs;
      recordMetric({ id: requestId, method, path: `${servicePath}${path}`, statusCode, durationMs: duration, ip, ts: new Date().toISOString(), service: servicePath });

      const axiosErr = err as AxiosError;
      if (axiosErr.code === 'ECONNREFUSED') {
        this.logger.error(`[${requestId}] Service unavailable: ${servicePath}`);
        throw new HttpException({ message: `Service ${servicePath} is unavailable`, requestId }, HttpStatus.SERVICE_UNAVAILABLE);
      }
      if (axiosErr.code === 'ETIMEDOUT' || axiosErr.code === 'ECONNABORTED') {
        throw new HttpException({ message: 'Upstream request timed out', requestId }, HttpStatus.GATEWAY_TIMEOUT);
      }
      this.logger.error(`[${requestId}] Proxy error: ${err.message}`);
      const detail = axiosErr.response?.data;
      throw new BadGatewayException({ message: detail || 'Upstream error', requestId });
    }
  }

  getMetrics() {
    const total = METRICS.length;
    const byService: Record<string, number> = {};
    const byStatus:  Record<string, number> = {};
    let totalDuration = 0;
    let errors = 0;
    for (const m of METRICS) {
      byService[m.service] = (byService[m.service] ?? 0) + 1;
      const bucket = String(Math.floor(m.statusCode / 100)) + 'xx';
      byStatus[bucket] = (byStatus[bucket] ?? 0) + 1;
      totalDuration += m.durationMs;
      if (m.statusCode >= 500) errors++;
    }
    return {
      total,
      errors,
      avgDurationMs: total > 0 ? Math.round(totalDuration / total) : 0,
      byService,
      byStatus,
      recent: METRICS.slice(-20).reverse(),
    };
  }

  getRateLimitInfo(ip: string) {
    const w = RATE_WINDOWS.get(ip);
    if (!w) return { remaining: RATE_LIMIT, resetAt: null };
    return { remaining: Math.max(0, RATE_LIMIT - w.count), resetAt: new Date(w.resetAt).toISOString() };
  }
}
