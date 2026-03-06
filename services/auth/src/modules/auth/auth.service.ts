import {
  Injectable, UnauthorizedException, ForbiddenException,
  ConflictException, NotFoundException,
} from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import * as bcrypt from 'bcrypt';
import { authenticator } from 'otplib';
import { toDataURL } from 'qrcode';
import { UsersService } from '../users/users.service';
import { User, UserRole } from '../users/user.entity';

export interface LoginDto  { username: string; password: string; totpCode?: string; }
export interface RegisterDto { email: string; username: string; password: string; role?: UserRole; }
export interface TokenResponse {
  accessToken: string; tokenType: 'bearer'; expiresIn: number;
  user: { id: string; username: string; role: string; mfaEnabled: boolean };
}

// Simple in-memory token blacklist (use Redis in production)
const TOKEN_BLACKLIST = new Set<string>();

// Simple in-memory audit log (persist to DB in production)
const AUDIT_LOG: Array<{ ts: string; action: string; userId?: string; ip?: string; detail?: any }> = [];

function _audit(action: string, userId?: string, ip?: string, detail?: any) {
  const entry = { ts: new Date().toISOString(), action, userId, ip, detail };
  AUDIT_LOG.push(entry);
  if (AUDIT_LOG.length > 5000) AUDIT_LOG.shift();
}

@Injectable()
export class AuthService {
  constructor(
    private readonly users: UsersService,
    private readonly jwt: JwtService,
  ) {}

  async register(dto: RegisterDto): Promise<TokenResponse> {
    const user = await this.users.create({
      email: dto.email,
      username: dto.username,
      password: dto.password,
      role: dto.role,
    });
    _audit('user.registered', user.id, undefined, { email: user.email });
    return this.buildToken(user);
  }

  async login(dto: LoginDto, ip: string): Promise<TokenResponse> {
    const user = await this.users.findByUsername(dto.username);
    if (!user || !user.isActive) throw new UnauthorizedException('Invalid credentials');

    if (user.lockedUntil && user.lockedUntil > new Date()) {
      _audit('login.blocked_locked', user.id, ip);
      throw new ForbiddenException(`Account locked until ${user.lockedUntil.toISOString()}`);
    }

    const valid = await this.users.verifyPassword(user, dto.password);
    if (!valid) {
      await this.users.incrementFailedAttempts(user.id);
      _audit('login.failed_password', user.id, ip);
      throw new UnauthorizedException('Invalid credentials');
    }

    if (user.mfaEnabled) {
      if (!dto.totpCode) throw new UnauthorizedException('TOTP code required');
      const isValid = authenticator.verify({ token: dto.totpCode, secret: user.mfaSecret! });
      if (!isValid) {
        _audit('login.failed_mfa', user.id, ip);
        throw new UnauthorizedException('Invalid TOTP code');
      }
    }

    await this.users.updateLastLogin(user.id, ip);
    _audit('login.success', user.id, ip);
    return this.buildToken(user);
  }

  async logout(token: string): Promise<void> {
    TOKEN_BLACKLIST.add(token);
    _audit('logout');
  }

  isTokenBlacklisted(token: string): boolean {
    return TOKEN_BLACKLIST.has(token);
  }

  async setupMfa(userId: string): Promise<{ secret: string; qrCodeUrl: string }> {
    const user = await this.users.findById(userId);
    const secret = authenticator.generateSecret();
    const otpauth = authenticator.keyuri(user.email, 'DataLink', secret);
    const qrCodeUrl = await toDataURL(otpauth);
    // Secret is pending verification  do NOT enable yet
    return { secret, qrCodeUrl };
  }

  async verifyAndEnableMfa(userId: string, totpCode: string, secret: string): Promise<{ enabled: boolean }> {
    const isValid = authenticator.verify({ token: totpCode, secret });
    if (!isValid) throw new UnauthorizedException('Invalid TOTP code');
    await this.users.saveMfaSecret(userId, secret);
    _audit('mfa.enabled', userId);
    return { enabled: true };
  }

  async disableMfa(userId: string): Promise<void> {
    await this.users.disableMfa(userId);
    _audit('mfa.disabled', userId);
  }

  async refreshToken(userId: string): Promise<TokenResponse> {
    const user = await this.users.findById(userId);
    return this.buildToken(user);
  }

  async updateProfile(userId: string, dto: Partial<{ email: string; username: string; firstName: string; lastName: string }>): Promise<User> {
    return this.users.updateProfile(userId, dto);
  }

  async changePassword(userId: string, currentPassword: string, newPassword: string): Promise<void> {
    const user = await this.users.findById(userId);
    const valid = await this.users.verifyPassword(user, currentPassword);
    if (!valid) throw new UnauthorizedException('Current password is incorrect');
    await this.users.updatePassword(userId, newPassword);
    _audit('password.changed', userId);
  }

  async listUsers(opts: { limit: number; offset: number; role?: string }): Promise<{ users: Partial<User>[]; total: number }> {
    return this.users.findAll(opts);
  }

  async getUser(id: string): Promise<User> {
    return this.users.findById(id);
  }

  async adminUpdateUser(id: string, dto: { role?: UserRole; isActive?: boolean }): Promise<User> {
    return this.users.adminUpdate(id, dto);
  }

  async deleteUser(id: string): Promise<void> {
    _audit('user.deleted', id);
    return this.users.delete(id);
  }

  async getAuditLog(opts: { userId?: string; limit: number }): Promise<any[]> {
    let items = [...AUDIT_LOG].reverse();
    if (opts.userId) items = items.filter(e => e.userId === opts.userId);
    return items.slice(0, opts.limit);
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
