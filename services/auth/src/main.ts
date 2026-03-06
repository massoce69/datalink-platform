import { NestFactory } from '@nestjs/core';
import { FastifyAdapter, NestFastifyApplication } from '@nestjs/platform-fastify';
import { ValidationPipe } from '@nestjs/common';
import { AppModule } from './app.module';
import { UsersService } from './modules/users/users.service';
import { UserRole } from './modules/users/user.entity';

async function bootstrap() {
  const app = await NestFactory.create<NestFastifyApplication>(AppModule, new FastifyAdapter({ logger: true }));
  app.useGlobalPipes(new ValidationPipe({ whitelist: true, transform: true }));
  app.setGlobalPrefix('api/v1');

  // ── Seed default accounts on first run ────────────────────────────────────
  const users = app.get(UsersService);
  const seeds = [
    { username: 'admin',    email: 'admin@datalink.local',    role: UserRole.ADMIN,    password: 'admin1234'    },
    { username: 'analyst',  email: 'analyst@datalink.local',  role: UserRole.ANALYST,  password: 'analyst1234'  },
    { username: 'viewer',   email: 'viewer@datalink.local',   role: UserRole.VIEWER,   password: 'viewer1234'   },
    { username: 'auditor',  email: 'auditor@datalink.local',  role: UserRole.AUDITOR,  password: 'auditor1234'  },
  ];

  for (const seed of seeds) {
    try {
      const existing = await users.findByUsername(seed.username).catch(() => null);
      if (!existing) {
        await users.create({
          username: seed.username,
          email:    seed.email,
          password: seed.password,
          role:     seed.role,
        });
        console.log(`[Auth] Seeded user: ${seed.username} (${seed.role})`);
      }
    } catch (e: any) {
      console.warn(`[Auth] Seed skipped for ${seed.username}: ${e.message}`);
    }
  }

  await app.listen(parseInt(process.env.PORT ?? '3001'), '0.0.0.0');
  console.log('[Auth] Running on port', process.env.PORT ?? '3001');
}
bootstrap();

