import { Injectable, UnauthorizedException, ForbiddenException } from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import { authenticator } from 'otplib';
import { toDataURL } from 'qrcode';
import { UsersService } from '../users/users.service';
import { User } from '../users/user.entity';

export interface LoginDto {
  username: string;
  password: string;
  totpCode?: string;
}

export interface TokenResponse {
  accessToken: string;
  tokenType: 'bearer';
  expiresIn: number;
  user: { id: string; username: string; role: string; mfaEnabled: boolean };
}

@Injectable()
export class AuthService {
  constructor(
    private readonly users: UsersService,
    private readonly jwt: JwtService,
  ) {}

  async login(dto: LoginDto, ip: string): Promise<TokenResponse> {
    const user = await this.users.findByUsername(dto.username);
    if (!user || !user.isActive) throw new UnauthorizedException('Invalid credentials');

    // Lockout check
    if (user.lockedUntil && user.lockedUntil > new Date()) {
      throw new ForbiddenException(`Account locked until ${user.lockedUntil.toISOString()}`);
    }

    const valid = await this.users.verifyPassword(user, dto.password);
    if (!valid) {
      await this.users.incrementFailedAttempts(user.id);
      throw new UnauthorizedException('Invalid credentials');
    }

    // MFA validation
    if (user.mfaEnabled) {
      if (!dto.totpCode) throw new UnauthorizedException('TOTP code required');
      const isValid = authenticator.verify({ token: dto.totpCode, secret: user.mfaSecret! });
      if (!isValid) throw new UnauthorizedException('Invalid TOTP code');
    }

    await this.users.updateLastLogin(user.id, ip);
    return this.buildToken(user);
  }

  async setupMfa(userId: string): Promise<{ secret: string; qrCodeUrl: string }> {
    const user = await this.users.findById(userId);
    const secret = authenticator.generateSecret();
    const otpauth = authenticator.keyuri(user.email, 'DataLink', secret);
    const qrCodeUrl = await toDataURL(otpauth);
    await this.users.saveMfaSecret(userId, secret);
    return { secret, qrCodeUrl };
  }

  async refreshToken(userId: string): Promise<TokenResponse> {
    const user = await this.users.findById(userId);
    return this.buildToken(user);
  }

  private buildToken(user: User): TokenResponse {
    const payload = { sub: user.id, username: user.username, role: user.role };
    const accessToken = this.jwt.sign(payload);
    return {
      accessToken,
      tokenType: 'bearer',
      expiresIn: 3600,
      user: { id: user.id, username: user.username, role: user.role, mfaEnabled: user.mfaEnabled },
    };
  }
}
