import Link from 'next/link';
import { PageScaffold } from '@/components/scaffold/PageScaffold';

export default function RegisterPage() {
  return (
    <main className="min-h-screen flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        <PageScaffold
          title="Register"
          description="Create your TopStep AI Trader account. Full registration flow with email verification and KYC ships in Step 4."
        />
        <p className="text-sm text-fg-muted text-center mt-4">
          Already have an account?{' '}
          <Link href="/login" className="text-accent hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
