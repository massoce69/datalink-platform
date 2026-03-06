import {
  Controller, Post, Get, Body, Req, UseGuards, HttpCode, HttpStatus,
} from '@nestjs/common';
import { FastifyRequest } from 'fastify';
import { IsString, IsOptional } from 'class-validator';
import { AuthService } from './auth.service';
import { JwtAuthGuard } from '../rbac/jwt-auth.guard';
import { CurrentUser } from '../rbac/current-user.decorator';

class LoginDto {
  @IsString() username: string;
  @IsString() password: string;
  @IsOptional() @IsString() totpCode?: string;
}

class RegisterDto {
  @IsString() email: string;
  @IsString() username: string;
  @IsString() password: string;
}

@Controller('auth')
export class AuthController {
  constructor(private readonly authService: AuthService) {}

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

  @Post('mfa/setup')
  @UseGuards(JwtAuthGuard)
  async setupMfa(@CurrentUser() user: { userId: string }) {
    return this.authService.setupMfa(user.userId);
  }

  @Get('me')
  @UseGuards(JwtAuthGuard)
  async me(@CurrentUser() user: any) {
    return user;
  }
}
