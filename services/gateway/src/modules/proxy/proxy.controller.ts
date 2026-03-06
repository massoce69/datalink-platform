import {
  All, Controller, Req, Res, Param, UseGuards, Logger,
} from '@nestjs/common';
import { FastifyRequest, FastifyReply } from 'fastify';
import { ProxyService, SERVICE_ROUTES } from './proxy.service';
import { JwtAuthGuard } from '../auth-guard/jwt-auth.guard';

@Controller()
export class ProxyController {
  private readonly logger = new Logger(ProxyController.name);
  private readonly publicPaths = ['/api/v1/auth/login', '/api/v1/auth/register', '/api/v1/health'];

  constructor(private readonly proxy: ProxyService) {}

  @All(':service*')
  @UseGuards(JwtAuthGuard)
  async proxyRequest(@Req() req: FastifyRequest, @Res() res: FastifyReply) {
    const url = req.url; // e.g. /api/v1/graph/nodes
    const segments = url.replace('/api/v1', '').split('/');
    const servicePath = '/' + segments[1]; // e.g. /graph
    const downstreamPath = '/' + segments.slice(2).join('/');

    const sanitizedHeaders: Record<string, string> = {};
    for (const [k, v] of Object.entries(req.headers)) {
      if (typeof v === 'string') sanitizedHeaders[k] = v;
    }

    const { data, status } = await this.proxy.forward(
      servicePath,
      req.method,
      downstreamPath,
      req.body,
      sanitizedHeaders,
    );
    return res.status(status).send(data);
  }
}
