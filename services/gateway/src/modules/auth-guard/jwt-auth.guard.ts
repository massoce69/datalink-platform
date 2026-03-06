import { Injectable, ExecutionContext } from '@nestjs/common';
import { AuthGuard } from '@nestjs/passport';

const PUBLIC_PREFIXES = [
  '/api/v1/auth/login',
  '/api/v1/auth/register',
  '/api/v1/auth/health',
  '/api/v1/health',
  '/api/health',
  '/health',
];

@Injectable()
export class JwtAuthGuard extends AuthGuard('jwt') {
  canActivate(context: ExecutionContext) {
    const request = context.switchToHttp().getRequest();
    const url: string = request.url ?? request.raw?.url ?? '';
    const path = url.split('?')[0];

    if (PUBLIC_PREFIXES.some((p) => path.startsWith(p))) {
      return true;
    }
    return super.canActivate(context);
  }
}
