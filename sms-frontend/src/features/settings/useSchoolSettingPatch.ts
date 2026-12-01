import toast from 'react-hot-toast'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { getApiErrorMessage } from '@/utils'
import {
  SCHOOL_ALERTS_QUERY_KEY,
  SCHOOL_SETTINGS_QUERY_KEY,
  TRANSITION_STATUS_QUERY_KEY,
  updateSchoolSettings,
} from './services'
import { ADMIN_DASHBOARD_QUERY_KEY } from '@/features/dashboard/utils'
import type { SchoolSettings } from './types'

type Options = {
  refreshAlerts?: boolean
}

export function useSchoolSettingPatch({ refreshAlerts = false }: Options = {}) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: updateSchoolSettings,
    onMutate: async (patch: Partial<SchoolSettings>) => {
      const previous = queryClient.getQueryData<SchoolSettings>([SCHOOL_SETTINGS_QUERY_KEY])
      if (previous) {
        queryClient.setQueryData<SchoolSettings>([SCHOOL_SETTINGS_QUERY_KEY], {
          ...previous,
          ...patch,
        })
      }
      await queryClient.cancelQueries({ queryKey: [SCHOOL_SETTINGS_QUERY_KEY] })
      return { previous }
    },
    onError: (error, _patch, context) => {
      if (context?.previous) {
        queryClient.setQueryData([SCHOOL_SETTINGS_QUERY_KEY], context.previous)
      }
      toast.error(getApiErrorMessage(error, 'Unable to save this setting'))
    },
    onSuccess: (saved) => {
      queryClient.setQueryData([SCHOOL_SETTINGS_QUERY_KEY], saved)
      if (!refreshAlerts) return
      void queryClient.invalidateQueries({ queryKey: [SCHOOL_ALERTS_QUERY_KEY] })
      void queryClient.invalidateQueries({ queryKey: [TRANSITION_STATUS_QUERY_KEY] })
      void queryClient.invalidateQueries({ queryKey: [ADMIN_DASHBOARD_QUERY_KEY] })
    },
  })
}
