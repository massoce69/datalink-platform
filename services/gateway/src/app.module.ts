import { Module } from '@nestjs/common';
import { ConfigModule } from '@nestjs/config';
import { ThrottlerModule } from '@nestjs/throttler';
import { TerminusModule } from '@nestjs/terminus';
import { GraphQLModule } from '@nestjs/graphql';
import { ApolloDriver, ApolloDriverConfig } from '@nestjs/apollo';
import { HealthController } from './modules/health/health.controller';
import { ProxyModule } from './modules/proxy/proxy.module';
import { AuthGuardModule } from './modules/auth-guard/auth-guard.module';

@Module({
  imports: [
    ConfigModule.forRoot({ isGlobal: true }),

    ThrottlerModule.forRoot([{ ttl: 60_000, limit: 300 }]),

    TerminusModule,

    GraphQLModule.forRoot<ApolloDriverConfig>({
      driver: ApolloDriver,
      autoSchemaFile: true,
      playground: process.env.NODE_ENV !== 'production',
      context: ({ request, reply }) => ({ request, reply }),
    }),

    ProxyModule,
    AuthGuardModule,
  ],
  controllers: [HealthController],
})
export class AppModule {}
