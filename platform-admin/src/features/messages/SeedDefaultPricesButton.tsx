import { useMutation, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { GhostButton } from './components/ui'
import { errorMessage } from './lib'
import { seedDefaultPricing, type SeededPricingDefaults } from './services'

function resultMessage(result: SeededPricingDefaults) {
  const parts: string[] = []
  if (result.sms_created > 0) {
    parts.push(result.sms_created === 1 ? '1 SMS price' : `${result.sms_created} SMS prices`)
  }
  if (result.email_created) parts.push('the email price')
  if (result.provider_accounts_created > 0) {
    parts.push(
      result.provider_accounts_created === 1
        ? '1 provider account'
        : `${result.provider_accounts_created} provider accounts`,
    )
  }
  if (parts.length === 0) return 'Default prices were already in place.'
  return `Added ${parts.join(', ')}. Existing prices were left as they are.`
}

export default function SeedDefaultPricesButton() {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: seedDefaultPricing,
    onSuccess: (result) => {
      toast.success(resultMessage(result))
      void queryClient.invalidateQueries({ queryKey: ['platform-messages-sms-encodings'] })
      void queryClient.invalidateQueries({ queryKey: ['platform-messages-sms-encodings-history'] })
      void queryClient.invalidateQueries({ queryKey: ['platform-messages-email-pricing'] })
      void queryClient.invalidateQueries({ queryKey: ['platform-messages-email-pricing-history'] })
      void queryClient.invalidateQueries({ queryKey: ['platform-messages-providers'] })
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  return (
    <GhostButton
      disabled={mutation.isPending}
      onClick={() => {
        const confirmed = window.confirm(
          'Fill any missing SMS prices, the email price, and the Arkesel and Amazon SES account rows? Prices you already set stay as they are.',
        )
        if (confirmed) mutation.mutate()
      }}
    >
      {mutation.isPending ? 'Seeding…' : 'Seed missing prices'}
    </GhostButton>
  )
}
