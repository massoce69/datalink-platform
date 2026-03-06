import { Injectable, NotFoundException, ConflictException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import * as bcrypt from 'bcrypt';
import { User, UserRole } from './user.entity';

export interface CreateUserDto {
  email: string;
  username: string;
  password: string;
  role?: UserRole;
}

@Injectable()
export class UsersService {
  constructor(@InjectRepository(User) private readonly repo: Repository<User>) {}

  async create(dto: CreateUserDto): Promise<User> {
    const exists = await this.repo.findOne({ where: [{ email: dto.email }, { username: dto.username }] });
    if (exists) throw new ConflictException('Email or username already taken');
    const passwordHash = await bcrypt.hash(dto.password, 12);
    const user = this.repo.create({ ...dto, passwordHash, password: undefined } as any);
    return this.repo.save(user);
  }

  async findByEmail(email: string): Promise<User | null> {
    return this.repo.findOne({ where: { email } });
  }

  async findByUsername(username: string): Promise<User | null> {
    return this.repo.findOne({ where: { username } });
  }

  async findById(id: string): Promise<User> {
    const user = await this.repo.findOne({ where: { id } });
    if (!user) throw new NotFoundException(`User ${id} not found`);
    return user;
  }

  async updateLastLogin(id: string, ip: string): Promise<void> {
    await this.repo.update(id, { lastLoginAt: new Date(), lastLoginIp: ip, failedLoginAttempts: 0 });
  }

  async incrementFailedAttempts(id: string): Promise<void> {
    await this.repo.increment({ id }, 'failedLoginAttempts', 1);
    const user = await this.findById(id);
    if (user.failedLoginAttempts >= 5) {
      await this.repo.update(id, { lockedUntil: new Date(Date.now() + 15 * 60_000) });
    }
  }

  async saveMfaSecret(id: string, secret: string): Promise<void> {
    await this.repo.update(id, { mfaSecret: secret, mfaEnabled: true });
  }

  async disableMfa(id: string): Promise<void> {
    await this.repo.update(id, { mfaEnabled: false, mfaSecret: null as any });
  }

  async findAll(): Promise<User[]> {
    return this.repo.find({ select: ['id', 'email', 'username', 'role', 'isActive', 'createdAt', 'lastLoginAt'] as any });
  }

  async verifyPassword(user: User, password: string): Promise<boolean> {
    return bcrypt.compare(password, user.passwordHash);
  }
}
