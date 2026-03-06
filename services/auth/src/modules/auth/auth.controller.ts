import {
  Controller, Post, Get, Patch, Delete, Body, Req, Param, Query,
  UseGuards, HttpCode, HttpStatus, ForbiddenException,
} from '@nestjs/common';
import { FastifyRequest } from 'fastify';
import { IsString, IsOptional, IsEmail, MinLength, IsEnum } from 'class-validator';
import { AuthService } from './auth.service';
import { JwtAuthGuard } from '../rbac/jwt-auth.guard';
import { CurrentUser } from '../rbac/current-user.decorator';
import { UserRole } from '../users/user.entity';

class LoginDto {
  @IsString() username: string;
  @IsString() password: string;
  @IsOptional() @IsString() totpCode?: string;
}

class RegisterDto {
  @IsEmail() email: string;
  @IsString() username: string;
  @IsString() @MinLength(8) password: string;
  @IsOptional() @IsEnum(UserRole) role?: UserRole;
}

class ChangePasswordDto {
  @IsString() currentPassword: string;
  @IsString() @MinLength(8) newPassword: string;
}

class UpdateProfileDto {
  @IsOptional() @IsEmail() email?: string;
  @IsOptional() @IsString() username?: string;
  @IsOptional() @IsString() firstName?: string;
  @IsOptional() @IsString() lastName?: string;
}

class VerifyMfaDto {
  @IsString() totpCode: string;
  @IsString() secret: string;
}

class AdminUpdateUserDto {
  @IsOptional() @IsEnum(UserRole) role?: UserRole;
  @IsOptional() isActive?: boolean;
}

@Controller('auth')
export class AuthController {
  constructor(private readonly authService: AuthService) {}

  @Post('register')
  @HttpCode(HttpStatus.CREATED)
  async register(@Body() dto: RegisterDto) {
    return this.authService.register(dto);
  }

  @Post('login')
  @HttpCode(HttpStatus.OK)
  async login(@Body() dto: LoginDto, @Req() req: FastifyRequest) {
    const ip = (req.headers['x-forwarded-for'] as string) || req.ip || 'unknown';
    return this.authService.login(dto, ip);
  }

  @Post('refresh')
  @UseGuards(JwtAuthGuard)
  @HttpCode(HttpStatus.OK)
  async refresh(@CurrentUser() user: { userId: string }) {
    return this.authService.refreshToken(user.userId);
  }

  @Post('logout')
  @UseGuards(JwtAuthGuard)
  @HttpCode(HttpStatus.NO_CONTENT)
  async logout(@Req() req: FastifyRequest) {
    const token = (req.headers['authorization'] as string)?.replace('Bearer ', '') ?? '';
    await this.authService.logout(token);
  }

  @Get('me')
  @UseGuards(JwtAuthGuard)
  async me(@CurrentUser() user: any) {
    return user;
  }

  @Patch('profile')
  @UseGuards(JwtAuthGuard)
  async updateProfile(@CurrentUser() user: { userId: string }, @Body() dto: UpdateProfileDto) {
    return this.authService.updateProfile(user.userId, dto);
  }

  @Post('change-password')
  @UseGuards(JwtAuthGuard)
  @HttpCode(HttpStatus.NO_CONTENT)
  async changePassword(@CurrentUser() user: { userId: string }, @Body() dto: ChangePasswordDto) {
    return this.authService.changePassword(user.userId, dto.currentPassword, dto.newPassword);
  }

  @Post('mfa/setup')
  @UseGuards(JwtAuthGuard)
  async setupMfa(@CurrentUser() user: { userId: string }) {
    return this.authService.setupMfa(user.userId);
  }

  @Post('mfa/verify')
  @UseGuards(JwtAuthGuard)
  async verifyMfa(@CurrentUser() user: { userId: string }, @Body() dto: VerifyMfaDto) {
    return this.authService.verifyAndEnableMfa(user.userId, dto.totpCode, dto.secret);
  }

  @Post('mfa/disable')
  @UseGuards(JwtAuthGuard)
  @HttpCode(HttpStatus.NO_CONTENT)
  async disableMfa(@CurrentUser() user: { userId: string }) {
    return this.authService.disableMfa(user.userId);
  }

  @Get('users')
  @UseGuards(JwtAuthGuard)
  async listUsers(
    @CurrentUser() user: { role: string },
    @Query('limit') limit = 50,
    @Query('offset') offset = 0,
    @Query('role') role?: string,
  ) {
    if (user.role !== UserRole.ADMIN) throw new ForbiddenException('Admin only');
    return this.authService.listUsers({ limit: +limit, offset: +offset, role });
  }

  @Get('users/:id')
  @UseGuards(JwtAuthGuard)
  async getUser(@CurrentUser() user: { userId: string; role: string }, @Param('id') id: string) {
    if (user.role !== UserRole.ADMIN && user.userId !== id) throw new ForbiddenException('Forbidden');
    return this.authService.getUser(id);
  }

  @Patch('users/:id')
  @UseGuards(JwtAuthGuard)
  async adminUpdateUser(@CurrentUser() user: { role: string }, @Param('id') id: string, @Body() dto: AdminUpdateUserDto) {
    if (user.role !== UserRole.ADMIN) throw new ForbiddenException('Admin only');
    return this.authService.adminUpdateUser(id, dto);
  }

  @Delete('users/:id')
  @UseGuards(JwtAuthGuard)
  @HttpCode(HttpStatus.NO_CONTENT)
  async deleteUser(@CurrentUser() user: { role: string }, @Param('id') id: string) {
    if (user.role !== UserRole.ADMIN) throw new ForbiddenException('Admin only');
    return this.authService.deleteUser(id);
  }

  @Get('audit-log')
  @UseGuards(JwtAuthGuard)
  async auditLog(@CurrentUser() user: { role: string }, @Query('userId') userId?: string, @Query('limit') limit = 100) {
    if (user.role !== UserRole.ADMIN) throw new ForbiddenException('Admin only');
    return this.authService.getAuditLog({ userId, limit: +limit });
  }

  @Get('health')
  health() {
    return { status: 'healthy', service: 'auth', timestamp: new Date().toISOString() };
  }
}
