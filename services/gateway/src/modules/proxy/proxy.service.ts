import { Injectable, Logger, BadGatewayException } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import axios, { AxiosInstance } from 'axios';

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

@Injectable()
export class ProxyService {
  private readonly logger = new Logger(ProxyService.name);
  private readonly clients: Map<string, AxiosInstance> = new Map();

  constructor(private readonly config: ConfigService) {
    for (const [path, envKey] of Object.entries(SERVICE_ROUTES)) {
      const baseURL = this.config.get<string>(envKey, `http://localhost:${3001 + Object.keys(SERVICE_ROUTES).indexOf(path)}`);
      this.clients.set(path, axios.create({ baseURL, timeout: 30_000 }));
    }
  }

  async forward(servicePath: string, method: string, path: string, body: unknown, headers: Record<string, string>) {
    const client = this.clients.get(servicePath);
    if (!client) throw new BadGatewayException(`No route for ${servicePath}`);

    try {
      const { data, status } = await client.request({
        method,
        url: path,
        data: body,
        headers: {
          ...headers,
          'X-Forwarded-By': 'datalink-gateway',
        },
      });
      return { data, status };
    } catch (err: any) {
      this.logger.error(`Proxy error to ${servicePath}: ${err.message}`);
      throw new BadGatewayException(err.response?.data?.detail ?? 'Upstream error');
    }
  }
}
