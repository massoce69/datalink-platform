import {
  All, Controller, Get, Req, Res, UseGuards, Logger,
} from '@nestjs/common';
import { FastifyRequest, FastifyReply } from 'fastify';
import { ProxyService } from './proxy.service';
import { JwtAuthGuard } from '../auth-guard/jwt-auth.guard';

@Controller()
export class ProxyController {
  private readonly logger = new Logger(ProxyController.name);

  // Public paths that bypass JWT guard
  private readonly publicPrefixes = [
    '/api/v1/auth/login',
    '/api/v1/auth/register',
    '/api/v1/auth/health',
    '/api/v1/health',
  ];

  constructor(private readonly proxy: ProxyService) {}

  @Get('metrics')
  getMetrics() {
    return this.proxy.getMetrics();
  }

  @All('*')
  @UseGuards(JwtAuthGuard)
  async proxyRequest(@Req() req: FastifyRequest, @Res() res: FastifyReply) {
    const url  = req.url;
    // Strip /api/v1 prefix if present
    const path = url.replace(/^\/api\/v1/, '').replace(/^\/api/, '');
    // e.g. /graph/nodes/123?foo=bar
    const slashIdx = path.indexOf('/', 1);
    const servicePath    = slashIdx > 0 ? path.slice(0, slashIdx) : path;
    const downstreamPath = slashIdx > 0 ? path.slice(slashIdx)    : '/';

    const ip = (req.headers['x-forwarded-for'] as string)?.split(',')[0]?.trim() || req.ip || '0.0.0.0';

    const sanitizedHeaders: Record<string, string> = {};
    for (const [k, v] of Object.entries(req.headers)) {
      if (typeof v === 'string') sanitizedHeaders[k] = v;
    }

    try {
      const { data, status, headers } = await this.proxy.forward(
        servicePath,
        req.method,
        downstreamPath,
        req.body,
        sanitizedHeaders,
        ip,
      );

      // Forward upstream headers (except hop-by-hop)
      for (const [k, v] of Object.entries(headers)) {
        try { res.header(k, v as string); } catch {}
      }

      return res.status(status).send(data);
    } catch (err: any) {
      const statusCode = err?.status ?? err?.statusCode ?? 502;
      const message    = err?.response ?? err?.message ?? 'Gateway error';
      return res.status(statusCode).send({ statusCode, message, timestamp: new Date().toISOString() });
    }
  }
}
